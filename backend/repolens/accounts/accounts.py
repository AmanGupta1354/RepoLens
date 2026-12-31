"""Accounts: sign up, sign in, sign out, and a new password for someone who forgot it.

RepoLens sends no email. So everybody gets a recovery code once, and that code allows a new password.
"""

import hmac
import re
import secrets
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from repolens.accounts.passwords import NOBODY, hash_code, hash_password, hash_token, is_password, new_recovery_code
from repolens.db import Database, now

SESSION_DAYS = 30
MIN_PASSWORD = 8
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class AccountError(Exception):
    """A problem worth showing to the user as it is written."""


@dataclass(frozen=True)
class Account:
    id: str
    email: str


def clean_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL.fullmatch(email):
        raise AccountError("Enter an email address like name@example.com.")
    return email


def check_password(password: str, email: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"The password needs at least {MIN_PASSWORD} characters.")
    if password.lower() == email:
        raise AccountError("The password must not be your email address.")


def sign_up(db: Database, email: str, password: str) -> tuple[Account, str]:
    """Returns the account and its recovery code, which is not stored and cannot be shown again."""
    email = clean_email(email)
    check_password(password, email)
    account, code = Account(uuid.uuid4().hex, email), new_recovery_code()
    row = (account.id, email, hash_password(password), hash_code(code), now())
    try:
        with db.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")  # two people cannot both be the first one
            is_first = connection.execute("SELECT 1 FROM accounts").fetchone() is None
            connection.execute("INSERT INTO accounts (id, email, password, recovery, created_at) VALUES (?, ?, ?, ?, ?)", row)
            if is_first:
                take_over(connection, account.id)
    except sqlite3.IntegrityError:
        raise AccountError("This email address already has an account. Sign in instead.") from None
    return account, code


def take_over(connection: sqlite3.Connection, account_id: str) -> None:
    """Reports and chats from the time before there were accounts belong to whoever set RepoLens up: the first account."""
    connection.execute(
        "INSERT INTO account_reports (account_id, analysis_id, added_at, started)"
        " SELECT ?, id, created_at, 0 FROM analyses WHERE status IN ('complete', 'partial')",
        (account_id,),
    )
    connection.execute("UPDATE chat_messages SET account_id = ? WHERE account_id IS NULL", (account_id,))


def find(db: Database, email: str) -> sqlite3.Row | None:
    with db.connect() as connection:
        return connection.execute("SELECT * FROM accounts WHERE email = ?", (email.strip().lower(),)).fetchone()


def sign_in(db: Database, email: str, password: str) -> Account:
    row = find(db, email)
    # The same work and the same words in both cases, so nobody learns which email addresses have an account.
    if not is_password(password, row["password"] if row else NOBODY) or row is None:
        raise AccountError("The email address or the password is wrong.")
    return Account(row["id"], row["email"])


def reset_password(db: Database, email: str, code: str, password: str) -> tuple[Account, str]:
    """Every code works once. All devices are signed out, because someone else may have known the old password."""
    row = find(db, email)
    if row is None or not hmac.compare_digest(hash_code(code), row["recovery"]):
        raise AccountError("The email address or the recovery code is wrong.")
    check_password(password, row["email"])
    new_code = new_recovery_code()
    with db.connect() as connection:
        changed = connection.execute(
            "UPDATE accounts SET password = ?, recovery = ? WHERE id = ? AND recovery = ?",
            (hash_password(password), hash_code(new_code), row["id"], row["recovery"]),
        )
        if changed.rowcount == 0:  # the same code was used at the same moment
            raise AccountError("The email address or the recovery code is wrong.")
        connection.execute("DELETE FROM sessions WHERE account_id = ?", (row["id"],))
    return Account(row["id"], row["email"]), new_code


# --- sessions ---


def open_session(db: Database, account: Account) -> str:
    """Returns the token for the cookie. Only its hash is stored, so a stolen database signs nobody in."""
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(UTC) + timedelta(days=SESSION_DAYS)).isoformat(timespec="milliseconds")
    with db.connect() as connection:
        connection.execute("DELETE FROM sessions WHERE expires_at < ?", (now(),))
        connection.execute("INSERT INTO sessions VALUES (?, ?, ?)", (hash_token(token), account.id, expires))
    return token


def account_of(db: Database, token: str | None) -> Account | None:
    if not token:
        return None
    with db.connect() as connection:
        row = connection.execute(
            "SELECT id, email FROM sessions JOIN accounts ON id = account_id WHERE token_hash = ? AND expires_at >= ?",
            (hash_token(token), now()),
        ).fetchone()
    return Account(row["id"], row["email"]) if row else None


def end_session(db: Database, token: str) -> None:
    with db.connect() as connection:
        connection.execute("DELETE FROM sessions WHERE token_hash = ?", (hash_token(token),))


class Attempts:
    """Stops guessing: after 5 wrong passwords or codes for one email address, it has to wait."""

    MOST = 5
    SECONDS = 15 * 60

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock, self.lock = clock, threading.Lock()
        self.times: dict[str, list[float]] = {}  # when each email address was tried

    def begin(self, email: str) -> bool:
        """Counts the try before the password is checked, so that many tries at once do not slip through."""
        email, oldest = email.strip().lower(), self.clock() - self.SECONDS
        with self.lock:
            recent = {name: [t for t in times if t > oldest] for name, times in self.times.items()}
            self.times = {name: times for name, times in recent.items() if times}  # forget the old ones
            if len(self.times.get(email, [])) >= self.MOST:
                return False
            self.times.setdefault(email, []).append(self.clock())
            return True

    def succeeded(self, email: str) -> None:
        with self.lock:
            self.times.pop(email.strip().lower(), None)
