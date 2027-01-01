import os
import subprocess
import sys
from importlib.metadata import requires

import pytest
from typer.testing import CliRunner

from quick_capture.config import AppConfig, load_config
from quick_capture.main import app

DATE = "2024-02-29"
NOTE = f"daily/{DATE}.md"


def invoke(*args):
    return CliRunner().invoke(app, list(args), env={"COLUMNS": "240"})


@pytest.fixture
def shared(tmp_path):
    path = tmp_path / ".work-context-sync" / "config.yaml"
    path.parent.mkdir()
    return path


def test_yaml_is_a_runtime_dependency():
    assert any(dep.lower().startswith("pyyaml>=") for dep in requires("quick-capture"))


def test_shared_yaml_routes_capture_and_expands_literal_aliases(shared, tmp_path):
    shared.write_text(
        "vault_path: ~/Graph\ntimezone: UTC\nunrelated: true\n"
        "qcapture:\n"
        "  aliases:\n"
        "    project: '[[café/project]]'\n"
        "    docs: '[[R&D\\Docs]]'\n"
        "  section_mappings:\n"
        "    note: Inbox\n",
        encoding="utf-8",
    )
    result = invoke("capture", "PROJECT docs nextproject", "--date", DATE)
    assert result.exit_code == 0, result.output
    path = tmp_path / "Graph" / NOTE
    text = path.read_text(encoding="utf-8")
    expected = "[[café/project]] [[R&D\\Docs]] nextproject"
    assert expected in text.split("## Inbox")[1]
    assert expected in result.output
    assert "Section: Inbox" in result.output
    assert not (tmp_path / "Knowledge").exists()


def test_config_precedence(shared, tmp_path, monkeypatch):
    local = tmp_path / ".quick-capture" / "config.yaml"
    local.parent.mkdir()
    local.write_text("vault_path: ~/local")
    assert load_config().vault_path == tmp_path / "local"
    shared.write_text("vault_path: ~/shared\nqcapture:\n  aliases: {bob: '@Bob'}")
    assert load_config().vault_path == tmp_path / "shared"
    (tmp_path / ".env").write_text("VAULT_PATH=~/dotenv")
    assert load_config().vault_path == tmp_path / "dotenv"
    monkeypatch.setenv("VAULT_PATH", "~/environment")
    assert load_config().vault_path == tmp_path / "environment"
    assert load_config().qcapture.aliases == {"bob": "@Bob"}
    assert AppConfig(vault_path="~/init").vault_path == tmp_path / "init"
    result = invoke("task", "bob", "-d", DATE)
    assert result.exit_code == 0
    assert "@Bob" in (tmp_path / "environment" / NOTE).read_text(encoding="utf-8")
    assert len(list(tmp_path.rglob("*.md"))) == 1


@pytest.mark.parametrize(
    "settings",
    [
        "defaults: &base {vault_path: ~/one}\n<<: *base\nvault_path: ~/two",
        "defaults: &base {<<: {vault_path: ~/one}, vault_path: ~/two}\n<<: *base",
        "base: &base {&key vault_path: ~/one}\nchild: &child {<<: *base, *key: ~/two}\n<<: *child",
        "base: &base {&key vault_path: ~/one}\n<<: [{*key: ~/two}, *base]",
        "base: &base {vault_path: ~/two}\n<<: [*base, {<<: *base, vault_path: ~/one}]",
    ],
)
def test_shared_yaml_can_merge_defaults_and_override_them(shared, tmp_path, settings):
    shared.write_text(settings)
    assert load_config().vault_path == tmp_path / "two"
    result = invoke("capture", "synthetic", "--date", DATE)
    assert result.exit_code == 0, result.output
    assert list(tmp_path.rglob("*.md")) == [tmp_path / "two" / NOTE]


@pytest.mark.parametrize(
    "settings",
    [
        'unrelated: {true: first, "true": second}',
        'flag: &flag yes\nunrelated: {*flag: first, "yes": second}',
        'unrelated: {<<: {true: first}, yes: override, "<<": literal}',
        "unrelated: {=: literal}",
        "unrelated: {!!str {=: flag}: first, true: second}",
    ],
)
def test_distinct_yaml_keys_preserve_capture_destination(shared, tmp_path, settings):
    shared.write_text(f"vault_path: ~/graph\n{settings}")
    result = invoke("capture", "synthetic", "--date", DATE)
    assert result.exit_code == 0, result.output
    assert list(tmp_path.rglob("*.md")) == [tmp_path / "graph" / NOTE]


def test_alias_only_yaml_uses_default_vault(shared, tmp_path):
    shared.write_text("qcapture:\n  aliases: {bob: '@Bob'}")
    result = invoke("q", "bob", "-d", DATE)
    assert result.exit_code == 0
    assert "@Bob" in (tmp_path / "Knowledge" / NOTE).read_text(encoding="utf-8")


def test_other_shared_settings_allow_explicit_destination(shared, tmp_path, monkeypatch):
    shared.write_text("unrelated: true\nqcapture:\n  aliases: {bob: '@Bob'}")
    monkeypatch.setenv("VAULT_PATH", "~/explicit")
    result = invoke("q", "bob", "-d", DATE)
    assert result.exit_code == 0
    assert "@Bob" in (tmp_path / "explicit" / NOTE).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "yaml",
    [
        "vault_path: [private-value",
        "",
        "null",
        "[]",
        "false",
        "{}",
        "vault-path: ~/private-value",
        "vault-path: ~/private-value\nqcapture:\n  aliases: {bob: '@Bob'}",
        "qcapture:\n  vault_path: ~/private-value",
        "vault_path:",
        "vault_path: ''",
        "vault_path: '  '",
        "vault_path: [private-value]",
        "vault_path: ~/one\nvault_path: ~/two",
        "vault_path: ~/one\n!!str {=: vault_path}: ~/two",
        "<<: {vault_path: ~/one, !!str {=: vault_path}: ~/two}",
        "<<: {vault_path: ~/one, vault_path: ~/two}",
        "<<: {vault_path: ~/one}\n<<: {vault_path: ~/two}",
        "<<: {vault_path: !unknown private-value}\nvault_path: ~/two",
        "<<: [{vault_path: ~/one}, private-value]",
        "<<: !unknown [{vault_path: ~/one}]",
        "vault_path: ~/graph\nunrelated: &loop {<<: *loop}",
        "vault_path: ~/graph\nunrelated: &loop [{<<: *loop}]",
        "vault_path: ~/graph\nunrelated: {true: private-value, yes: second}",
        "vault_path: ~/graph\nunrelated: {true: private-value, 1: second}",
        "vault_path: ~/graph\nflag: &flag yes\nunrelated: {*flag: private-value, true: second}",
        "vault_path: ~/graph\nunrelated: {<<: {0x10: private-value, 16: second}}",
        'vault_path: ~/graph\nunrelated: {=: private-value, "=": second}',
        "vault_path: ~/graph\nqcapture:\n  aliases: [private-value]",
    ],
)
def test_invalid_yaml_refuses_capture_without_disclosing_values(shared, tmp_path, yaml):
    shared.write_text(yaml)
    result = invoke("capture", "synthetic", "--date", DATE)
    assert result.exit_code == 1
    assert "configuration" in result.output.lower()
    assert "private-value" not in result.output
    assert list(tmp_path.iterdir()) == [shared.parent]


def test_unreadable_config_does_not_fall_back(shared, tmp_path):
    shared.mkdir()
    local = tmp_path / ".quick-capture" / "config.yaml"
    local.parent.mkdir()
    local.write_text("vault_path: ~/local")
    result = invoke("task", "synthetic", "--date", DATE)
    assert result.exit_code == 1
    assert "configuration" in result.output.lower()
    assert set(tmp_path.iterdir()) == {shared.parent, local.parent}


def test_dangling_shared_directory_link_does_not_fall_back(tmp_path):
    shared_dir = tmp_path / ".work-context-sync"
    shared_dir.symlink_to(tmp_path / "missing", target_is_directory=True)
    local = tmp_path / ".quick-capture" / "config.yaml"
    local.parent.mkdir()
    local.write_text("vault_path: ~/local")
    result = invoke("q", "synthetic", "-d", DATE)
    assert result.exit_code == 1
    assert set(tmp_path.iterdir()) == {shared_dir, local.parent}


@pytest.mark.parametrize("override", ["VAULT_PATH", 'VAULT_PATH="private-value'])
def test_invalid_dotenv_does_not_fall_back(shared, tmp_path, override):
    shared.write_text("vault_path: ~/graph")
    dotenv = tmp_path / ".env"
    dotenv.write_text(override)
    result = invoke("q", "synthetic", "-d", DATE)
    assert result.exit_code == 1
    assert "configuration" in result.output.lower()
    assert "private-value" not in result.output
    assert set(tmp_path.iterdir()) == {shared.parent, dotenv}


def test_empty_environment_override_never_writes_to_cwd(shared, tmp_path, monkeypatch):
    shared.write_text("vault_path: ~/graph")
    monkeypatch.setenv("VAULT_PATH", "")
    result = invoke("capture", "synthetic", "--date", DATE)
    assert result.exit_code == 1
    assert list(tmp_path.iterdir()) == [shared.parent]


@pytest.mark.parametrize(
    "command,section,marker",
    [("q", "Notes", "- "), ("task", "Work Log", "- LATER "), ("idea", "Notes", "- 💡 ")],
)
def test_shortcuts_write_once_and_report_success(tmp_path, command, section, marker):
    result = invoke(command, "keep [/b]", "-d", DATE)
    assert result.exit_code == 0, result.output
    text = (tmp_path / "Knowledge" / NOTE).read_text(encoding="utf-8")
    assert text.count("keep [/b]") == 1
    assert f"## {section}\n{marker}" in text
    assert "Capture Success" in result.output
    assert "keep [/b]" in result.output


def test_capture_and_list_preserve_literal_rich_syntax(tmp_path):
    content = "keep [/b] [red]café[/red] :smile: [[page]]"
    result = invoke("capture", content, "--date", DATE)
    text = (tmp_path / "Knowledge" / NOTE).read_text(encoding="utf-8")
    assert text.count(content) == 1
    assert result.exit_code == 0, result.output
    assert content in result.output
    listed = invoke("list", "--date", DATE)
    assert listed.exit_code == 0
    assert content in listed.output


def test_legacy_stdout_encoding_does_not_report_failure_after_write(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "quick_capture", "idea", "keep [/b]", "-d", DATE],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
    )
    text = (tmp_path / "Knowledge" / NOTE).read_text(encoding="utf-8")
    assert text.count("keep [/b]") == 1
    assert "💡" in text
    assert result.returncode == 0, result.stderr
    assert b"Capture Success" in result.stdout
    assert b"keep [/b]" in result.stdout


def test_literal_config_path_alias_and_section(shared, tmp_path):
    shared.write_text("vault_path: '~/[red]Graph'\nqcapture:\n  aliases: {bob: 'Bob [/b]'}")
    cfg = invoke("config")
    assert cfg.exit_code == 0
    assert "[red]Graph" in cfg.output
    assert "bob → Bob [/b]" in cfg.output
    result = invoke("capture", "bob", "--section", "Extra [/b]", "--date", DATE)
    assert result.exit_code == 0
    assert "Section: Extra [/b]" in result.output
    assert "Bob [/b]" in result.output
    assert "## Extra [/b]" in (tmp_path / "[red]Graph" / NOTE).read_text(encoding="utf-8")


def test_config_without_aliases_still_shows_vault():
    result = invoke("config")
    assert result.exit_code == 0
    assert "Vault Path:" in result.output
    assert "Knowledge" in result.output
    assert "(none configured)" in result.output
