"""Reads settings.toml."""

import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    rates: dict[str, Decimal]  # client -> euros per hour
    upload_url: str
    emails: dict[str, str]  # client -> address


def load_settings(path: Path) -> Settings:
    with path.open("rb") as file:
        content = tomllib.load(file, parse_float=Decimal)
    rates = {client: Decimal(rate) for client, rate in content["rates"].items()}
    return Settings(rates, content["upload_url"], content["emails"])
