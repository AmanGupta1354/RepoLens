"""Makes the invoice of one client."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from timesheet.entries import Entry

CENT = Decimal("0.01")
TAX = Decimal("0.19")


@dataclass(frozen=True)
class Invoice:
    number: int
    client: str
    month: date
    lines: list[str]
    hours: Decimal
    net: Decimal
    tax: Decimal

    @property
    def total(self) -> Decimal:
        return self.net + self.tax


def to_cents(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, ROUND_HALF_UP)


def make_invoice(number: int, client: str, month: date, entries: Iterable[Entry], rate: Decimal) -> Invoice:
    """Every entry of the client becomes one line, so that the client can check the hours."""
    worked = (entry for entry in entries if entry.client == client)
    hours = sum((entry.hours for entry in worked), Decimal(0))
    lines = [f"{entry.day:%d.%m.}  {entry.hours:>6.2f} h  {entry.task}" for entry in worked]
    net = to_cents(hours * rate)
    return Invoice(number, client, month, lines, hours, net, to_cents(net * TAX))


def write_invoice(invoice: Invoice) -> str:
    return "\n".join(
        [
            f"Invoice {invoice.number}",
            f"{invoice.client}, {invoice.month:%m/%Y}",
            "",
            *invoice.lines,
            "",
            f"Hours: {invoice.hours:.2f}",
            f"Net:   {invoice.net} EUR",
            f"Tax:   {invoice.tax} EUR",
            f"Total: {invoice.total} EUR",
            "",
        ]
    )
