import os
import subprocess

import pytest
import yaml
from pydantic import ValidationError

from repolens.settings import ROOT, Config, find_shared_keys, load_settings


def real_config():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def test_real_config_is_valid_and_matches_the_brief():
    config = Config.model_validate(real_config())
    assert config.budget.max_calls == 40
    assert config.budget.max_calls_per_model == {"hydrogen": 6}
    assert config.models["hydrogen"].limits.rpd == 20
    assert config.roles["verifier"][0] != config.roles["reviewer"][0]


@pytest.mark.parametrize(
    "break_it, message",
    [
        (lambda c: c["roles"].update(chat=["missing"]), "unknown model"),
        (lambda c: c["roles"].update(chat=[]), "has no models"),
        (lambda c: c["roles"].update(chat=["gemini_embed"]), "only use chat models"),
        (lambda c: c["models"]["kimi"].update(provider="missing"), "unknown provider"),
        (lambda c: c["budget"].update(max_cals=3), "Extra inputs"),
    ],
)
def test_config_mistakes_are_reported(break_it, message):
    config = real_config()
    break_it(config)
    with pytest.raises(ValidationError, match=message):
        Config.model_validate(config)


def test_keys_are_read_from_env_file_but_never_exported(settings):
    assert settings.key_for("groq") == "fake-groq-key"
    assert "fake-groq-key" not in os.environ.values()


def test_keys_in_the_shell_environment_are_ignored(make_settings, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "from-shell")
    assert make_settings().key_for("groq") is None


def test_keys_are_hidden_when_settings_are_printed(settings):
    assert "fake-" not in repr(settings)
    assert "fake-" not in settings.model_dump_json()


def test_missing_env_file_and_blank_keys_are_allowed(tmp_path, make_settings):
    assert load_settings(env_path=tmp_path / "nothing").keys == {}
    assert make_settings(GROQ_API_KEY="").why_unusable("groq") == "GROQ_API_KEY is not set in .env"


def test_readme_names_every_key():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    needed = {p["key_name"] for p in real_config()["providers"].values() if "key_name" in p}
    assert all(f"{name}=" in readme for name in needed)


def test_a_key_pasted_twice_is_reported(make_settings):
    settings = make_settings(GEMINI_API_KEY="fake-same", GROQ_API_KEY="fake-same", NVIDIA_API_KEY="fake-other")
    assert find_shared_keys(settings) == [["GEMINI_API_KEY", "GROQ_API_KEY"]]


def test_git_ignores_secrets_and_data():
    def ignored(name):
        return subprocess.run(["git", "check-ignore", "-q", name], cwd=ROOT).returncode == 0

    assert ignored(".env") and ignored(".env.local") and ignored("data/repo.db")
    assert not ignored("README.md")
