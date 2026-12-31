"""SQLite storage. Each operation opens its own short connection, so threads never share one."""

import json
import sqlite3
from array import array
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, commit_sha TEXT NOT NULL,
    config_hash TEXT NOT NULL, status TEXT NOT NULL, error TEXT, created_at TEXT NOT NULL, finished_at TEXT
);
CREATE INDEX IF NOT EXISTS analyses_by_commit ON analyses (owner, name, commit_sha, config_hash);
CREATE TABLE IF NOT EXISTS stages (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    position INTEGER NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
    started_at TEXT, finished_at TEXT, PRIMARY KEY (analysis_id, name)
);
CREATE TABLE IF NOT EXISTS files (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    path TEXT NOT NULL, size INTEGER NOT NULL, text TEXT, skip_reason TEXT, language TEXT, problem TEXT,
    file_id TEXT, score REAL, reasons TEXT NOT NULL DEFAULT '[]', PRIMARY KEY (analysis_id, path)
);
CREATE TABLE IF NOT EXISTS symbols (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    path TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, qualname TEXT NOT NULL,
    start_line INTEGER NOT NULL, end_line INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS symbols_by_file ON symbols (analysis_id, path);
CREATE TABLE IF NOT EXISTS edges (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    src TEXT NOT NULL, dst TEXT NOT NULL, kind TEXT NOT NULL, exact INTEGER NOT NULL, line INTEGER NOT NULL,
    src_symbol TEXT NOT NULL, dst_symbol TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS edges_by_analysis ON edges (analysis_id);
CREATE TABLE IF NOT EXISTS routes (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    path TEXT NOT NULL, method TEXT NOT NULL, url TEXT NOT NULL, handler TEXT NOT NULL, line INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS artifacts (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    name TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY (analysis_id, name)
);
CREATE TABLE IF NOT EXISTS llm_cache (key TEXT PRIMARY KEY, reply TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vector_cache (key TEXT PRIMARY KEY, vector BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    commit_sha TEXT NOT NULL, path TEXT NOT NULL, symbol TEXT NOT NULL, kind TEXT NOT NULL,
    start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_by_file ON chunks (analysis_id, path, start_line);
CREATE VIRTUAL TABLE IF NOT EXISTS chunk_words USING fts5(name, body, tokenize = 'porter unicode61');
CREATE TABLE IF NOT EXISTS file_notes (
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    path TEXT NOT NULL, note TEXT NOT NULL, PRIMARY KEY (analysis_id, path)
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, citations TEXT NOT NULL,
    answered INTEGER NOT NULL, model TEXT NOT NULL, account_id TEXT
);
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, recovery TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS account_reports (
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    analysis_id TEXT NOT NULL REFERENCES analyses(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL, started INTEGER NOT NULL, PRIMARY KEY (account_id, analysis_id)
);
CREATE TABLE IF NOT EXISTS daily_questions (
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    day TEXT NOT NULL, used INTEGER NOT NULL, PRIMARY KEY (account_id, day)
);
CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, analysis_id TEXT, role TEXT NOT NULL, model TEXT NOT NULL,
    status TEXT NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, seconds REAL NOT NULL,
    reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS llm_calls_by_analysis ON llm_calls (analysis_id);
CREATE TABLE IF NOT EXISTS daily_usage (
    day TEXT NOT NULL, scope TEXT NOT NULL, requests INTEGER NOT NULL, tokens INTEGER NOT NULL,
    PRIMARY KEY (day, scope)
);
"""

FINISHED = ("complete", "partial", "failed", "interrupted", "cancelled")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")  # readers do not block the running job
            db.executescript(SCHEMA)
            # A database from the time before there were accounts lacks this column.
            if "account_id" not in [column["name"] for column in db.execute("PRAGMA table_info(chat_messages)")]:
                db.execute("ALTER TABLE chat_messages ADD COLUMN account_id TEXT")

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error, and always close."""
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA synchronous = NORMAL")  # safe with WAL, and far fewer slow disk syncs
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def create_analysis(self, analysis_id: str, owner: str, name: str, sha: str, config_hash: str, stages: list[str]) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO analyses (id, owner, name, commit_sha, config_hash, status, created_at)"
                " VALUES (?, ?, ?, ?, ?, 'queued', ?)",
                (analysis_id, owner, name, sha, config_hash, now()),
            )
            db.executemany(
                "INSERT INTO stages (analysis_id, position, name, status) VALUES (?, ?, ?, 'waiting')",
                [(analysis_id, i, stage) for i, stage in enumerate(stages)],
            )

    def find_reusable(self, owner: str, name: str, sha: str, config_hash: str) -> str | None:
        """Find a finished or running analysis of the same commit with the same settings."""
        with self.connect() as db:
            row = db.execute(
                "SELECT id FROM analyses WHERE lower(owner) = lower(?) AND lower(name) = lower(?) AND commit_sha = ?"
                " AND config_hash = ? AND status IN ('queued', 'running', 'complete') ORDER BY created_at DESC",
                (owner, name, sha, config_hash),
            ).fetchone()
        return row["id"] if row else None

    def set_status(self, analysis_id: str, status: str, error: str | None = None) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE analyses SET status = ?, error = ?, finished_at = ? WHERE id = ?",
                (status, error, now() if status in FINISHED else None, analysis_id),
            )
            if status in ("failed", "interrupted", "cancelled"):
                db.execute(
                    "UPDATE stages SET status = 'failed', finished_at = ? WHERE analysis_id = ? AND status = 'running'",
                    (now(), analysis_id),
                )

    def interrupt_unfinished(self) -> None:
        """Jobs live in memory, so any job still marked as running at startup was lost."""
        with self.connect() as db:
            rows = db.execute("SELECT id FROM analyses WHERE status IN ('queued', 'running')").fetchall()
        for row in rows:
            self.set_status(row["id"], "interrupted", "The server stopped during this analysis. Start it again.")

    def start_stage(self, analysis_id: str, stage: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE stages SET status = 'running', started_at = ? WHERE analysis_id = ? AND name = ?",
                (now(), analysis_id, stage),
            )

    def finish_stage(self, analysis_id: str, stage: str, detail: str, status: str = "done") -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE stages SET status = ?, detail = ?, finished_at = ? WHERE analysis_id = ? AND name = ?",
                (status, detail, now(), analysis_id, stage),
            )

    def progress(self, analysis_id: str) -> dict | None:
        with self.connect() as db:
            analysis = db.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
            if analysis is None:
                return None
            stages = db.execute(
                "SELECT name, status, detail, started_at, finished_at FROM stages WHERE analysis_id = ? ORDER BY position",
                (analysis_id,),
            ).fetchall()
        return {**dict(analysis), "stages": [dict(stage) for stage in stages]}

    def files(self, analysis_id: str) -> list[dict]:
        """List files without their text, most important first."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT path, size, skip_reason, language, problem, file_id, reasons, note FROM files"
                " LEFT JOIN file_notes USING (analysis_id, path) WHERE analysis_id = ?"
                " ORDER BY score IS NULL, score DESC, path",
                (analysis_id,),
            ).fetchall()
        return [{**dict(row), "reasons": json.loads(row["reasons"])} for row in rows]

    def file(self, analysis_id: str, path: str) -> dict | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT path, language, text, skip_reason, problem, file_id, reasons, note FROM files"
                " LEFT JOIN file_notes USING (analysis_id, path) WHERE analysis_id = ? AND path = ?",
                (analysis_id, path),
            ).fetchone()
            if row is None:
                return None
            symbols = db.execute(
                "SELECT kind, name, qualname, start_line, end_line FROM symbols WHERE analysis_id = ? AND path = ?"
                " ORDER BY start_line, end_line DESC",
                (analysis_id, path),
            ).fetchall()
        return {**dict(row), "reasons": json.loads(row["reasons"]), "symbols": [dict(s) for s in symbols]}

    def save_artifact(self, analysis_id: str, name: str, content: str) -> None:
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO artifacts VALUES (?, ?, ?)", (analysis_id, name, content))

    def artifact(self, analysis_id: str, name: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT content FROM artifacts WHERE analysis_id = ? AND name = ?", (analysis_id, name)
            ).fetchone()
        return row["content"] if row else None

    def cached_reply(self, key: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT reply FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return row["reply"] if row else None

    def cache_reply(self, key: str, reply: str) -> None:
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO llm_cache VALUES (?, ?, ?)", (key, reply, now()))

    def log_llm_call(
        self,
        *,
        analysis_id: str | None,
        role: str,
        model: str,
        status: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        seconds: float = 0.0,
        reason: str = "",
    ) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO llm_calls (created_at, analysis_id, role, model, status, input_tokens, output_tokens,"
                " seconds, reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (now(), analysis_id, role, model, status, input_tokens, output_tokens, round(seconds, 2), reason),
            )

    def llm_calls(self, analysis_id: str | None) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM llm_calls WHERE analysis_id IS ? ORDER BY id", (analysis_id,)).fetchall()
        return [dict(row) for row in rows]

    def add_usage(self, day: str, scope: str, requests: int, tokens: int) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO daily_usage VALUES (?, ?, ?, ?) ON CONFLICT (day, scope) DO UPDATE"
                " SET requests = requests + excluded.requests, tokens = tokens + excluded.tokens",
                (day, scope, requests, tokens),
            )

    def usage(self, day: str, scope: str) -> tuple[int, int]:
        """Return (requests, tokens) used so far on that day."""
        with self.connect() as db:
            row = db.execute(
                "SELECT requests, tokens FROM daily_usage WHERE day = ? AND scope = ?", (day, scope)
            ).fetchone()
        return (row["requests"], row["tokens"]) if row else (0, 0)

    def cached_vectors(self, keys: list[str]) -> dict[str, list[float]]:
        marks = ",".join("?" * len(keys))
        with self.connect() as db:
            rows = db.execute(f"SELECT key, vector FROM vector_cache WHERE key IN ({marks})", keys).fetchall()
        return {row["key"]: array("f", row["vector"]).tolist() for row in rows}

    def cache_vectors(self, vectors: dict[str, list[float]]) -> None:
        rows = [(key, array("f", vector).tobytes()) for key, vector in vectors.items()]
        with self.connect() as db:
            db.executemany("INSERT OR REPLACE INTO vector_cache VALUES (?, ?)", rows)

    def model_usage(self, analysis_id: str) -> dict:
        """Count the LLM requests of an analysis. Chat and embeddings are not part of its budget."""
        with self.connect() as db:
            row = db.execute(
                "SELECT count(*) AS calls, coalesce(sum(input_tokens + output_tokens), 0) AS tokens FROM llm_calls"
                " WHERE analysis_id = ? AND status IN ('ok', 'error') AND role NOT IN ('chat', 'embeddings')",
                (analysis_id,),
            ).fetchone()
        return dict(row)
