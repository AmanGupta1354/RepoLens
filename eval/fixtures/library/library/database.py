"""The SQLite database of the library."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PATH = Path("library.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, salt BLOB NOT NULL, password BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, member_id INTEGER NOT NULL REFERENCES members(id), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS books (id INTEGER PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS loans (
    id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
    member_id INTEGER NOT NULL REFERENCES members(id), due_on TEXT NOT NULL,
    renewals INTEGER NOT NULL DEFAULT 0, returned_on TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_loan_per_book ON loans (book_id) WHERE returned_on IS NULL;
CREATE TABLE IF NOT EXISTS reservations (
    id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
    member_id INTEGER NOT NULL REFERENCES members(id), created_at TEXT NOT NULL, UNIQUE (book_id, member_id)
);
"""


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """One transaction: everything inside is saved together, or nothing is."""
    connection = sqlite3.connect(PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("BEGIN IMMEDIATE")  # so that two requests cannot count the same loans at the same time
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def create_tables() -> None:
    with connect() as connection:
        connection.executescript(SCHEMA)
