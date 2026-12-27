"""Reads the CSV file with the working hours."""

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Entry:
    day: date
    client: str
    task: str
    hours: Decimal


class BadRow(Exception):
    """Says which line of the file cannot be read."""


def hours_between(start: str, end: str) -> Decimal:
    """Work can go on after midnight, so an earlier end means the next day."""
    begin, finish = datetime.strptime(start, "%H:%M"), datetime.strptime(end, "%H:%M")
    if finish < begin:
        finish += timedelta(days=1)
    return Decimal((finish - begin).seconds) / 3600


def read_entries(path: Path) -> Iterator[Entry]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        for row in rows:
            try:
                hours = hours_between(row["start"], row["end"])
                yield Entry(date.fromisoformat(row["day"]), row["client"].strip(), row["task"].strip(), hours)
            except (KeyError, ValueError, AttributeError, TypeError) as problem:
                raise BadRow(f"Line {rows.line_num} of {path.name} cannot be read: {problem}") from None


def in_month(entries: Iterable[Entry], month: date) -> list[Entry]:
    """Keep the entries of the month that is billed. It is given as its first day."""
    return [entry for entry in entries if entry.day.month == month.month]
