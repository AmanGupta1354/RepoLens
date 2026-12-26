"""Writes the results of each stage to SQLite."""

import json

from repolens.db import Database
from repolens.ingest.git_fetch import SourceFile
from repolens.parsing.graph import Edge, FullRoute, RankedFile
from repolens.parsing.model import FileFacts
from repolens.parsing.repo_map import assign_file_ids


def save_files(db: Database, analysis_id: str, files: list[SourceFile]) -> None:
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO files (analysis_id, path, size, text, skip_reason) VALUES (?, ?, ?, ?, ?)",
            [(analysis_id, f.path, f.size, f.text, f.skip_reason) for f in files],
        )


def save_facts(db: Database, analysis_id: str, facts: dict[str, FileFacts]) -> None:
    with db.connect() as connection:
        connection.executemany(
            "UPDATE files SET language = ?, problem = ? WHERE analysis_id = ? AND path = ?",
            [(fact.language, fact.problem, analysis_id, path) for path, fact in facts.items()],
        )
        connection.executemany(
            "INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(analysis_id, s.path, s.kind, s.name, s.qualname, s.start, s.end) for f in facts.values() for s in f.symbols],
        )


def save_graph(
    db: Database, analysis_id: str, edges: list[Edge], routes: list[FullRoute], ranked: list[RankedFile]
) -> None:
    ids = assign_file_ids(ranked)
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO edges VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(analysis_id, e.src, e.dst, e.kind, e.exact, e.line, e.src_symbol, e.dst_symbol, e.detail) for e in edges],
        )
        connection.executemany(
            "INSERT INTO routes VALUES (?, ?, ?, ?, ?, ?)",
            [(analysis_id, r.path, r.method, r.url, r.handler, r.line) for r in routes],
        )
        connection.executemany(
            "UPDATE files SET file_id = ?, score = ?, reasons = ? WHERE analysis_id = ? AND path = ?",
            [(ids[r.path], r.score, json.dumps(r.reasons), analysis_id, r.path) for r in ranked],
        )


def save_notes(db: Database, analysis_id: str, notes: dict[str, str]) -> None:
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO file_notes VALUES (?, ?, ?)", [(analysis_id, path, note) for path, note in notes.items()]
        )
