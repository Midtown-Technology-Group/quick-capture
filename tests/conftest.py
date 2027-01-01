import os

import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Never consult a developer's shared config, environment or working .env."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for key in os.environ.copy():
        if key.lower() in {"vault_path", "qcapture", "timezone"}:
            monkeypatch.delenv(key)
