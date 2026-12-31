"""What an account has used today, and which reports it has.

The free AI quota is shared by everybody, so one account may only use a part of it. A day begins at midnight UTC.
"""

from datetime import UTC, datetime, timedelta

from repolens.db import Database, now

STARTS_AGAIN = "The limit starts again at midnight UTC."


def today() -> str:
    return datetime.now(UTC).date().isoformat()


def next_day() -> str:
    """The moment at which the limits start again."""
    return f"{datetime.fromisoformat(today()).date() + timedelta(days=1)}T00:00:00+00:00"


# --- analyses: counted from the reports that the account started ---


def add_report(db: Database, account_id: str, analysis_id: str, *, started: bool) -> None:
    """A report that already existed is added too, but only the ones that the account started count."""
    with db.connect() as connection:
        connection.execute(
            "INSERT INTO account_reports (account_id, analysis_id, added_at, started) VALUES (?, ?, ?, ?)"
            " ON CONFLICT DO UPDATE SET added_at = excluded.added_at WHERE started = 0",
            (account_id, analysis_id, now(), started),
        )


def analyses_today(db: Database, account_id: str) -> int:
    """An analysis that broke does not count. One that was cancelled does, because it has used some quota."""
    with db.connect() as connection:
        row = connection.execute(
            "SELECT count(*) AS used FROM account_reports JOIN analyses ON id = analysis_id"
            " WHERE account_id = ? AND started = 1 AND added_at >= ? AND status NOT IN ('failed', 'interrupted')",
            (account_id, today()),
        ).fetchone()
    return row["used"]


def has_started(db: Database, account_id: str, analysis_id: str) -> bool:
    with db.connect() as connection:
        row = connection.execute(
            "SELECT 1 FROM account_reports WHERE account_id = ? AND analysis_id = ? AND started = 1",
            (account_id, analysis_id),
        ).fetchone()
    return row is not None


def reports(db: Database, account_id: str) -> list[dict]:
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT id, owner, name, commit_sha, status, created_at FROM account_reports JOIN analyses ON id = analysis_id"
            " WHERE account_id = ? ORDER BY added_at DESC, created_at DESC",
            (account_id,),
        ).fetchall()
    return [dict(row) for row in rows]


# --- questions: counted before the model answers, so that many at once cannot pass the limit ---


def take_question(db: Database, account_id: str, limit: int) -> bool:
    with db.connect() as connection:
        done = connection.execute(
            "INSERT INTO daily_questions VALUES (?, ?, 1) ON CONFLICT DO UPDATE SET used = used + 1 WHERE used < ?",
            (account_id, today(), limit),
        )
    return done.rowcount == 1


def give_back_question(db: Database, account_id: str) -> None:
    """For a question that got no answer."""
    with db.connect() as connection:
        connection.execute(
            "UPDATE daily_questions SET used = used - 1 WHERE account_id = ? AND day = ? AND used > 0",
            (account_id, today()),
        )


def questions_today(db: Database, account_id: str) -> int:
    with db.connect() as connection:
        row = connection.execute(
            "SELECT used FROM daily_questions WHERE account_id = ? AND day = ?", (account_id, today())
        ).fetchone()
    return row["used"] if row else 0
