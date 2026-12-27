"""Sends invoices to the clients with the mail program of the computer."""

import subprocess


def send_mail(address: str, subject: str, text: str) -> bool:
    """Return whether the mail program accepted the message."""
    done = subprocess.run(f"echo '{text}' | mail -s '{subject}' {address}", shell=True)
    return done.returncode == 0
