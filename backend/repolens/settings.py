"""Loads config.yaml and .env, and checks them once at startup.

Keys are read from the .env file only. They are never copied into os.environ,
so child processes such as git and the scanners cannot inherit them.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

ROOT = Path(__file__).resolve().parents[2]


class StrictModel(BaseModel):
    """Rejects unknown fields, so a typo in config.yaml is an error."""

    model_config = ConfigDict(extra="forbid")


class Limits(StrictModel):
    """Requests/tokens per minute/day. None means no known limit."""

    rpm: int | None = None
    rpd: int | None = None
    tpm: int | None = None
    tpd: int | None = None


class Provider(StrictModel):
    base_url: str
    key_name: str | None = None  # name of the variable in .env; None means no key needed
    enabled: bool = True
    limits: Limits = Field(default_factory=Limits)
    day_resets_in: str = "UTC"  # time zone whose midnight starts a new daily quota


class Model(StrictModel):
    provider: str
    id: str
    kind: Literal["chat", "embedding"] = "chat"
    limits: Limits = Field(default_factory=Limits)
    params: dict[str, Any] = Field(default_factory=dict)  # sent with every request
    # Embedding models only. Search works better when a model knows a question from a document.
    query_params: dict[str, str] = Field(default_factory=dict)
    document_params: dict[str, str] = Field(default_factory=dict)
    query_template: str = "{text}"
    document_template: str = "{text}"
    each_text_is_a_request: bool = False  # Gemini counts every text in a batch against its limits
    max_texts: int | None = None  # embed at most this many per repository, to save daily quota
    thinking_tokens: int = Field(default=0, ge=0)  # extra output room for hidden reasoning
    follows_schema: bool = False  # the provider can force valid JSON; set it only after testing the model
    silence_seconds: int = Field(default=45, gt=0)  # give up after this long without a word


class Budget(StrictModel):
    max_calls: int = Field(gt=0)
    max_seconds: int = Field(default=600, gt=0)
    max_calls_per_model: dict[str, int] = Field(default_factory=dict)


class AccountLimits(StrictModel):
    """What one account may use in a day. 0 switches it off."""

    analyses_per_day: int = Field(ge=0)
    questions_per_day: int = Field(ge=0)


class Config(StrictModel):
    providers: dict[str, Provider]
    models: dict[str, Model]
    roles: dict[str, list[str]]
    budget: Budget
    accounts: AccountLimits

    @model_validator(mode="after")
    def names_must_exist(self) -> "Config":
        for provider in self.providers.values():
            ZoneInfo(provider.day_resets_in)  # raises ValueError if the time zone does not exist
        for name, model in self.models.items():
            if model.provider not in self.providers:
                raise ValueError(f"model '{name}' uses unknown provider '{model.provider}'")
        for role, names in self.roles.items():
            if not names:
                raise ValueError(f"role '{role}' has no models")
            for name in names:
                if name not in self.models:
                    raise ValueError(f"role '{role}' uses unknown model '{name}'")
            wanted = "embedding" if role == "embeddings" else "chat"
            if any(self.models[name].kind != wanted for name in names):
                raise ValueError(f"role '{role}' may only use {wanted} models")
        for name in self.budget.max_calls_per_model:
            if name not in self.models:
                raise ValueError(f"budget uses unknown model '{name}'")
        return self


class Settings(BaseModel):
    config: Config
    keys: dict[str, SecretStr]  # SecretStr prints as ********** if logged by mistake

    def key_for(self, provider_name: str) -> str | None:
        key_name = self.config.providers[provider_name].key_name
        secret = self.keys.get(key_name) if key_name else None
        return secret.get_secret_value() if secret else None

    def why_unusable(self, provider_name: str) -> str | None:
        """Return the reason a provider cannot be used, or None if it can."""
        provider = self.config.providers[provider_name]
        if not provider.enabled:
            return "disabled in config.yaml"
        if provider.key_name and not self.key_for(provider_name):
            return f"{provider.key_name} is not set in .env"
        return None


def find_shared_keys(settings: Settings) -> list[list[str]]:
    """Find variables that hold the same key, which means one was pasted in the wrong place."""
    names_by_key: dict[str, list[str]] = {}
    for name, secret in sorted(settings.keys.items()):
        names_by_key.setdefault(secret.get_secret_value(), []).append(name)
    return [names for names in names_by_key.values() if len(names) > 1]


def load_settings(config_path: Path = ROOT / "config.yaml", env_path: Path = ROOT / ".env") -> Settings:
    config = Config.model_validate(yaml.safe_load(config_path.read_text(encoding="utf-8")))
    values = dotenv_values(env_path, encoding="utf-8-sig")  # -sig: Windows editors may add a BOM
    wanted = {p.key_name for p in config.providers.values() if p.key_name}
    keys = {name: SecretStr(values[name].strip()) for name in wanted if (values.get(name) or "").strip()}
    return Settings(config=config, keys=keys)


@lru_cache
def get_settings() -> Settings:
    return load_settings()
