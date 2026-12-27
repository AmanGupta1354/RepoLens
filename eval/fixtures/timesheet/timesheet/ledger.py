"""Remembers in a JSON file which invoices exist, so that no number is used twice and nothing is billed twice."""

import json
from datetime import date
from pathlib import Path


def load(path: Path) -> dict[str, dict]:
    """Return invoice number -> client, month and total. A new ledger is empty."""
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    return json.loads(content) if content else {}


def next_number(path: Path) -> int:
    return max((int(number) for number in load(path)), default=0) + 1


def is_billed(path: Path, client: str, month: date) -> bool:
    key = f"{month:%Y-%m}"
    return any(one["client"] == client and one["month"] == key for one in load(path).values())


def add(path: Path, number: int, client: str, month: date, total: str) -> None:
    with path.open("w", encoding="utf-8") as file:
        invoices = load(path)
        invoices[str(number)] = {"client": client, "month": f"{month:%Y-%m}", "total": total}
        json.dump(invoices, file, indent=2)
