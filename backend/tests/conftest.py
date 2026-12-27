"""Shared test helpers. Tests use fake keys and never touch the network."""

import pytest

from repolens.review import scanners, secrets, workspace
from repolens.settings import load_settings

FAKE_KEYS = {"NVIDIA_API_KEY": "fake-nvidia-key", "GEMINI_API_KEY": "fake-gemini-key", "GROQ_API_KEY": "fake-groq-key"}


@pytest.fixture(autouse=True)
def no_scanners(monkeypatch, tmp_path):
    """The tests give the same result whether or not the scanners are installed. Some tests bring their own."""
    monkeypatch.setattr(workspace, "WORK", tmp_path / "scan")
    for module in (workspace, scanners, secrets):
        monkeypatch.setattr(module, "find_tool", lambda name: None)


@pytest.fixture
def make_settings(tmp_path):
    """Load the real config.yaml with a temporary .env file."""

    def make(**keys):
        env_file = tmp_path / ".env"
        env_file.write_text("".join(f"{k}={v}\n" for k, v in keys.items()), encoding="utf-8")
        return load_settings(env_path=env_file)

    return make


@pytest.fixture
def settings(make_settings):
    return make_settings(**FAKE_KEYS)
