"""Borrowing, renewing and returning books."""

import sqlite3
from datetime import date, timedelta

from library import fines, reservations

LOAN_DAYS = 21
MAX_LOANS = 5
MAX_RENEWALS = 2


class Refused(Exception):
    """Why something is not possible, in words for the member."""


def open_loans(connection: sqlite3.Connection, member_id: int) -> list[dict]:
    rows = connection.execute(
        "SELECT l.id, l.due_on, l.renewals, b.title FROM loans l JOIN books b ON b.id = l.book_id"
        " WHERE l.member_id = ? AND l.returned_on IS NULL ORDER BY l.due_on",
        (member_id,),
    )
    return [dict(row) for row in rows]


def find_open_loan(connection: sqlite3.Connection, loan_id: int, member_id: int) -> sqlite3.Row:
    loan = connection.execute(
        "SELECT * FROM loans WHERE id = ? AND member_id = ? AND returned_on IS NULL", (loan_id, member_id)
    ).fetchone()
    if loan is None:
        raise Refused("You have no such loan.")
    return loan


def borrow(connection: sqlite3.Connection, member_id: int, book_id: int, today: date) -> int:
    """Return the number of the new loan."""
    if len(open_loans(connection, member_id)) >= MAX_LOANS:
        raise Refused(f"You can borrow at most {MAX_LOANS} books at a time.")
    if reservations.next_in_line(connection, book_id) not in (None, member_id):
        raise Refused("Somebody else has reserved this book.")
    due_on = today + timedelta(days=LOAN_DAYS)
    try:
        loan = connection.execute(
            "INSERT INTO loans (book_id, member_id, due_on) VALUES (?, ?, ?)", (book_id, member_id, due_on.isoformat())
        )
    except sqlite3.IntegrityError:
        raise Refused("This book does not exist, or it is on loan.") from None
    reservations.fulfil(connection, member_id, book_id)
    return loan.lastrowid


def renew(connection: sqlite3.Connection, loan_id: int, member_id: int, today: date) -> str:
    """Give the member three more weeks, unless somebody waits for the book. Return the new due date."""
    loan = find_open_loan(connection, loan_id, member_id)
    if loan["renewals"] >= MAX_RENEWALS:
        raise Refused("You have renewed this loan too often.")
    if date.fromisoformat(loan["due_on"]) < today:
        raise Refused("This loan is overdue. Please return the book.")
    if reservations.next_in_line(connection, loan["book_id"]) not in (None, member_id):
        raise Refused("Somebody else has reserved this book.")
    due_on = (date.fromisoformat(loan["due_on"]) + timedelta(days=LOAN_DAYS)).isoformat()
    connection.execute("UPDATE loans SET due_on = ?, renewals = renewals + 1 WHERE id = ?", (due_on, loan_id))
    return due_on


def give_back(connection: sqlite3.Connection, loan_id: int, member_id: int, today: date) -> int:
    """Close the loan and return the fine in cents."""
    loan = find_open_loan(connection, loan_id, member_id)
    connection.execute("UPDATE loans SET returned_on = ? WHERE id = ?", (today.isoformat(), loan_id))
    return fines.fine_for(date.fromisoformat(loan["due_on"]), today)
