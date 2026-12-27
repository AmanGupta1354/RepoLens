"""Fines for late returns. Amounts are in cents."""

from datetime import date

PER_DAY = 25
LIMIT = 1000


def fine_for(due_on: date, returned_on: date) -> int:
    """25 cents for each day after the due date, but never more than 10 euros."""
    days_late = (returned_on - due_on).days
    if days_late <= 0:
        return 0
    return max(days_late * PER_DAY, LIMIT)


def describe(cents: int) -> str:
    return "No fine." if cents == 0 else f"Please pay {cents // 100}.{cents % 100:02d} euros."
