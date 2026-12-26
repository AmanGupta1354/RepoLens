"""Finds code by the words in it, using SQLite's full-text search."""

import re

from repolens.db import Database
from repolens.search.chunks import Chunk

STOP_WORDS = set(
    "a an and any are as at be been but by can code could did do does file files for from function get had has have how i"
    " if in into is it its me my of on or our please repo repository show so tell than that the their them then there"
    " these they this those to use used uses using was we were what when where which who why will with work works would you"
    " your explain".split()
)


def split_words(text: str) -> str:
    """queryDataset -> query Dataset. FTS5 already splits snake_case and paths."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)


def key_words(question: str) -> list[str]:
    words = re.findall(r"[^\W_]+", split_words(question).lower())
    return list(dict.fromkeys(word for word in words if len(word) > 1 and word not in STOP_WORDS))


def save_chunks(db: Database, analysis_id: str, commit_sha: str, chunks: list[Chunk]) -> list[int]:
    """Store the chunks and make them searchable. Returns their ids in the same order."""
    ids = []
    with db.connect() as connection:
        for c in chunks:
            cursor = connection.execute(
                "INSERT INTO chunks (analysis_id, commit_sha, path, symbol, kind, start_line, end_line, text)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (analysis_id, commit_sha, c.path, c.symbol, c.kind, c.start, c.end, c.text),
            )
            connection.execute(
                "INSERT INTO chunk_words (rowid, name, body) VALUES (?, ?, ?)",
                (cursor.lastrowid, split_words(f"{c.path} {c.symbol}"), split_words(c.text)),
            )
            ids.append(cursor.lastrowid)
    return ids


def search_words(db: Database, analysis_id: str, question: str, limit: int) -> list[int]:
    """Return chunk ids, best first. A match in a file or function name counts three times as much."""
    words = key_words(question)
    if not words:
        return []
    # Every word is quoted, so nothing in the question can act as search syntax.
    match = " OR ".join(f'"{word}"' for word in words)
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT chunks.id FROM chunk_words JOIN chunks ON chunks.id = chunk_words.rowid"
            " WHERE chunk_words MATCH ? AND chunks.analysis_id = ? ORDER BY bm25(chunk_words, 3.0, 1.0) LIMIT ?",
            (match, analysis_id, limit),
        ).fetchall()
    return [row["id"] for row in rows]
