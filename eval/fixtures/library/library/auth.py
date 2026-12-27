"""Login and sessions."""

import hashlib
import hmac
import secrets
import sqlite3
from datetime import UTC, datetime

SESSION_SECONDS = 2 * 60 * 60
NOBODY = {"id": None, "salt": bytes(16), "password": bytes(64)}


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def log_in(connection: sqlite3.Connection, email: str, password: str) -> str | None:
    """Return the token of a new session, or None if the email or the password is wrong."""
    member = connection.execute("SELECT * FROM members WHERE email = ?", (email,)).fetchone() or NOBODY
    # Also computed for unknown emails, so that the answer takes equally long.
    same = hmac.compare_digest(member["password"], hash_password(password, member["salt"]))
    if member["id"] is None or not same:
        return None
    token = secrets.token_urlsafe(32)
    connection.execute(
        "INSERT INTO sessions (token, member_id, created_at) VALUES (?, ?, ?)",
        (token, member["id"], datetime.now(UTC).isoformat()),
    )
    return token


def log_out(connection: sqlite3.Connection, token: str) -> None:
    connection.execute("DELETE FROM sessions WHERE token = ?", (token,))


def member_of(connection: sqlite3.Connection, token: str) -> int | None:
    """Return who is logged in with this token. A session ends two hours after the login."""
    session = connection.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
    if session is None:
        return None
    age = datetime.now(UTC) - datetime.fromisoformat(session["created_at"])
    if age.seconds > SESSION_SECONDS:
        return None
    return session["member_id"]
