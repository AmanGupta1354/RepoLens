"""The command line: python -m timesheet hours.csv 2026-03"""

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from timesheet import ledger
from timesheet.entries import BadRow, in_month, read_entries
from timesheet.invoice import make_invoice, write_invoice
from timesheet.mailing import send_mail
from timesheet.settings import load_settings
from timesheet.upload import upload


def to_month(text: str) -> date:
    return datetime.strptime(text, "%Y-%m").date()


def main() -> int:
    parser = argparse.ArgumentParser(prog="timesheet", description="Turn working hours into invoices.")
    parser.add_argument("hours", type=Path, help="the CSV file")
    parser.add_argument("month", type=to_month, help="such as 2026-03")
    parser.add_argument("--folder", type=Path, default=Path("invoices"), help="where the invoices go")
    parser.add_argument("--settings", type=Path, default=Path("settings.toml"))
    parser.add_argument("--upload", action="store_true", help="send them to the accounting service")
    parser.add_argument("--mail", action="store_true", help="mail them to the clients")
    options = parser.parse_args()

    settings = load_settings(options.settings)
    try:
        entries = in_month(read_entries(options.hours), options.month)
    except BadRow as problem:
        print(problem, file=sys.stderr)
        return 1
    unknown = {entry.client for entry in entries} - (settings.rates.keys() & settings.emails.keys())
    if unknown:
        print(f"No hourly rate or no email address for: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 1

    options.folder.mkdir(parents=True, exist_ok=True)
    book = options.folder / "ledger.json"
    not_sent = []
    for client in sorted({entry.client for entry in entries}):
        if ledger.is_billed(book, client, options.month):
            print(f"{client} already has an invoice for this month.")
            continue
        number = ledger.next_number(book)
        invoice = make_invoice(number, client, options.month, entries, settings.rates[client])
        text = write_invoice(invoice)
        path = options.folder / f"{number:04d}.txt"
        path.write_text(text, encoding="utf-8")
        ledger.add(book, number, client, options.month, str(invoice.total))
        print(f"{path}: {invoice.total} EUR")
        if options.upload and not upload(settings.upload_url, number, text):
            not_sent.append(number)
        if options.mail and not send_mail(settings.emails[client], f"Invoice {number}", text):
            not_sent.append(number)
    if not_sent:
        print(f"Please upload or mail these invoices by hand: {not_sent}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
