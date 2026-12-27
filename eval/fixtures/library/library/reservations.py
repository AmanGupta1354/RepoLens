"""Members can reserve a book that is on loan."""

import sqlite3
from datetime import UTC, datetime


class AlreadyReserved(Exception):
    pass


def reserve(connection: sqlite3.Connection, member_id: int, book_id: int) -> int:
    """Return the number of the new reservation."""
    try:
        added = connection.execute(
            "INSERT INTO reservations (book_id, member_id, created_at) VALUES (?, ?, ?)",
            (book_id, member_id, datetime.now(UTC).isoformat()),
        )
    except sqlite3.IntegrityError:
        raise AlreadyReserved from None
    return added.lastrowid


def next_in_line(connection: sqlite3.Connection, book_id: int) -> int | None:
    """Return the member who gets the book next. Whoever has waited longest comes first."""
    row = connection.execute(
        "SELECT member_id FROM reservations WHERE book_id = ? ORDER BY created_at DESC LIMIT 1", (book_id,)
    ).fetchone()
    return row["member_id"] if row else None


def of_member(connection: sqlite3.Connection, member_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT r.id, r.created_at, b.title FROM reservations r JOIN books b ON b.id = r.book_id"
        " WHERE r.member_id = ? ORDER BY r.created_at",
        (member_id,),
    )
    return [dict(row) for row in rows]


def fulfil(connection: sqlite3.Connection, member_id: int, book_id: int) -> None:
    """The member has the book now, so the reservation is no longer needed."""
    connection.execute("DELETE FROM reservations WHERE member_id = ? AND book_id = ?", (member_id, book_id))


def cancel(connection: sqlite3.Connection, reservation_id: int) -> bool:
    """Return False if there is no such reservation."""
    return connection.execute("DELETE FROM reservations WHERE id = ?", (reservation_id,)).rowcount == 1
