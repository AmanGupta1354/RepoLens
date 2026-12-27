"""Keeps the snippets in SQLite."""

import hashlib
import hmac
import os
import secrets
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

SCHEMA = """
CREATE TABLE IF NOT EXISTS snippets (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL,
    key_hash TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS snippets_by_end ON snippets (expires_at);
"""


@dataclass(frozen=True)
class Snippet:
    id: str
    title: str
    text: str
    created_at: float
    expires_at: float


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """One transaction: everything inside is saved together, or nothing is."""
    connection = sqlite3.connect(os.environ.get("SNIPPETS_DB", "snippets.db"))
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_tables() -> None:
    with connect() as connection:
        connection.executescript(SCHEMA)


def hash_key(key: str) -> str:
    """The key is long and random, so one fast hash is enough to keep it secret in the database."""
    return hashlib.sha256(key.encode()).hexdigest()


def add(connection: sqlite3.Connection, title: str, text: str, now: float, seconds: int) -> tuple[str, str]:
    """Return the id of the new snippet and the key that can delete it."""
    snippet_id, key = secrets.token_urlsafe(12), secrets.token_urlsafe(32)
    connection.execute(
        "INSERT INTO snippets (id, title, text, key_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?)",
        (snippet_id, title, text, hash_key(key), now, now + seconds),
    )
    return snippet_id, key


def get(connection: sqlite3.Connection, snippet_id: str, now: float) -> Snippet | None:
    row = connection.execute(
        "SELECT id, title, text, created_at, expires_at FROM snippets WHERE id = ? AND expires_at > ?",
        (snippet_id, now),
    ).fetchone()
    return Snippet(**dict(row)) if row else None


def delete(connection: sqlite3.Connection, snippet_id: str, key: str) -> bool:
    """Return False if there is no such snippet or the key is wrong."""
    row = connection.execute("SELECT key_hash FROM snippets WHERE id = ?", (snippet_id,)).fetchone()
    if row is None or not hmac.compare_digest(row["key_hash"], hash_key(key)):
        return False
    connection.execute("DELETE FROM snippets WHERE id = ?", (snippet_id,))
    return True


def delete_expired(connection: sqlite3.Connection, now: float) -> int:
    """Return how many were deleted."""
    return connection.execute("DELETE FROM snippets WHERE expires_at <= ?", (now,)).rowcount
