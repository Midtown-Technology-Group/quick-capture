"""
Configuration models for Quick Capture.

Shares config file with work-context-sync for vault path and timezone.
"""

import re
from pathlib import Path
from typing import Dict, Optional

import yaml
from dotenv.parser import parse_stream
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class _ConfigLoader(yaml.SafeLoader):
    """Reject ambiguous mappings instead of silently taking the last vault."""

    _MERGE_KEY = object()

    def _resolve_key(self, key: yaml.Node):
        # PyYAML consumes merge directives and treats the special '=' key as
        # a string during flattening. Neither tag has a scalar constructor.
        if key.tag == "tag:yaml.org,2002:merge":
            return self._MERGE_KEY
        if key.tag == "tag:yaml.org,2002:value":
            return self.construct_scalar(key)
        return self.construct_object(key)

    def _merge_defaults(self, node, merge):
        # Earlier mappings in a merge sequence win. Compare resolved keys here
        # because PyYAML can discard an override when aliases share a key node.
        if merge.end_mark is None:
            raise ValueError("Recursive YAML merge")
        sources = merge.value if isinstance(merge, yaml.SequenceNode) else [merge]
        defaults = {}
        for source in sources:
            if (
                not isinstance(source, yaml.MappingNode)
                or source is node
                or source.end_mark is None
            ):
                raise ValueError("Expected a complete mapping for YAML merge")
            for key, value in source.value:
                defaults.setdefault(self._resolve_key(key), (key, value))
        self.construct_object(merge)  # Validate even values hidden by overrides.
        return defaults

    def compose_mapping_node(self, anchor):
        node = super().compose_mapping_node(anchor)
        explicit = {}
        for key, value in node.value:
            resolved = self._resolve_key(key)
            if resolved in explicit:
                raise ValueError("Duplicate key in configuration")
            explicit[resolved] = (key, value)

        if self._MERGE_KEY in explicit:
            _, merge = explicit.pop(self._MERGE_KEY)
            node.value = list((self._merge_defaults(node, merge) | explicit).values())
        return node


def _config_exists(path: Path) -> bool:
    """Distinguish an absent file from an unusable file or broken link."""
    try:
        path.lstat()
    except FileNotFoundError:
        if path.parent.is_symlink() and not path.parent.is_dir():
            raise
        return False
    if not path.is_file():
        raise ValueError(f"Expected a regular configuration file at {path}")
    return True


def _check_dotenv(source) -> None:
    """Catch overrides that python-dotenv would silently drop before validation."""
    files = source.env_file
    if isinstance(files, (str, Path)):
        files = [files]
    for name in files or ():
        path = Path(name).expanduser()
        if not _config_exists(path):
            continue
        with path.open(encoding=source.env_file_encoding or "utf-8") as stream:
            for binding in parse_stream(stream):
                key = (binding.key or "").lower()
                if binding.error or (key in AppConfig.model_fields and binding.value is None):
                    raise ValueError(f"Invalid setting in {path} at line {binding.original.line}")


def _yaml_settings() -> dict:
    """Use the standalone file only when there is no shared file."""
    for directory in (".work-context-sync", ".quick-capture"):
        path = Path.home() / directory / "config.yaml"
        if not _config_exists(path):
            continue
        with path.open(encoding="utf-8") as stream:
            settings = yaml.load(stream, Loader=_ConfigLoader)
        if not isinstance(settings, dict) or not settings:
            raise ValueError(f"Expected a nonempty YAML mapping at {path}")
        if settings.keys() - AppConfig.model_fields.keys():
            # An unknown setting might be a misspelled vault_path. Require an
            # explicit destination in this file or a higher-priority source.
            settings.setdefault("vault_path", None)
        return settings
    return {}


class QCaptureConfig(BaseModel):
    """Quick-capture specific configuration."""

    model_config = ConfigDict(extra="forbid")

    aliases: Dict[str, str] = Field(default_factory=dict)
    default_section: str = "Work Log"
    section_mappings: Dict[str, str] = Field(
        default_factory=lambda: {
            "task": "Work Log",
            "idea": "Notes",
            "note": "Notes",
            "log": "Work Log",
        }
    )


class AppConfig(BaseSettings):
    """Main application configuration.

    Reads from ~/.work-context-sync/config.yaml (shared with work-context-sync)
    or ~/.quick-capture/config.yaml for qcapture-specific settings.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Shared with work-context-sync
    vault_path: Path = Field(default_factory=lambda: Path.home() / "Knowledge")
    timezone: str = Field(default="America/New_York")

    # Quick-capture specific
    qcapture: QCaptureConfig = Field(default_factory=QCaptureConfig)

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings
    ):
        """Retain the standard settings precedence above YAML and model defaults."""
        _check_dotenv(dotenv_settings)
        return init_settings, env_settings, dotenv_settings, file_secret_settings, _yaml_settings

    @field_validator("vault_path", mode="before")
    @classmethod
    def reject_blank_vault(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("vault_path must not be blank")
        return value

    @field_validator("vault_path")
    @classmethod
    def expand_vault_path(cls, v: Path) -> Path:
        """Expand user home directory in vault path."""
        return v.expanduser().resolve()

    @property
    def daily_notes_path(self) -> Path:
        """Path to daily notes folder."""
        return self.vault_path / "daily"

    def get_today_note_path(self, date_str: Optional[str] = None) -> Path:
        """Get path to today's (or specified) daily note.

        Args:
            date_str: Date in YYYY-MM-DD format. If None, uses today.

        Returns:
            Path to the daily note file.
        """
        from datetime import datetime

        if date_str is not None:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date_str):
                raise ValueError("Date must use YYYY-MM-DD format")
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        else:
            date_obj = datetime.now()

        return self.daily_notes_path / f"{date_obj.strftime('%Y-%m-%d')}.md"


def load_config() -> AppConfig:
    """Load configuration from file."""
    return AppConfig()
