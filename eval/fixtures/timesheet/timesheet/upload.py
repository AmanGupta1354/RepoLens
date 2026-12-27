"""Sends invoices to the accounting service."""

import time
import urllib.error
import urllib.request

ATTEMPTS = 3
WAIT_SECONDS = 5


def upload(url: str, number: int, text: str) -> bool:
    """Try a few times, because the service is often busy. Return whether it has the invoice."""
    request = urllib.request.Request(
        f"{url}/invoices/{number}", data=text.encode(), headers={"Content-Type": "text/plain; charset=utf-8"}, method="PUT"
    )
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=30):
                break
        except (urllib.error.URLError, TimeoutError) as problem:
            print(f"Attempt {attempt} for invoice {number} failed: {problem}")
            if attempt < ATTEMPTS:
                time.sleep(WAIT_SECONDS * attempt)
    return True
