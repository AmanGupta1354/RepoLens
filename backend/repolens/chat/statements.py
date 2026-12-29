"""Picks the statements of the report that help to answer a question.

Code shows how a project works, but rarely what it is for. The summary and the explanation say that, and every
statement in them already has real lines behind it. So the chat model always gets what the project is and which
problem it solves, and the other statements that fit the question.
"""

import json
import sqlite3
from dataclasses import dataclass
from itertools import groupby

from repolens.db import Database
from repolens.search.chunks import Chunk
from repolens.search.keyword import key_words
from repolens.tokens import estimate_tokens

# The words in brackets are not on the page. They are here because people ask with them.
LABELS = {
    "overview": "What the project is",
    "problem": "The problem it solves",
    "features": "What people can do with it (features)",
    "flow": "How it works, step by step",
    "ideas": "The ideas behind it (concepts)",
    "limits": "Its limits",
    "modules": "Its main parts (modules)",
    "stack": "Built with (technologies, tools, libraries)",
    "setup": "How to set it up (install, start, run)",
}
ALWAYS = ("overview", "problem")
MAX_PLACES = 3  # of one statement. An answer needs one or two
CONCLUDED = "(concluded) "  # marks what the project does not say itself


@dataclass(frozen=True)
class Statement:
    label: str
    text: str
    places: tuple[Chunk, ...]  # the lines behind it. The answer may cite them
    always: bool = False

    def as_text(self) -> str:
        return f"- {self.text} [{', '.join(f'{p.path}:{p.start}-{p.end}' for p in self.places)}]"


def load_statements(db: Database, analysis_id: str) -> list[Statement]:
    """Read them from the stored report. While the analysis runs, or in an old one, parts can be missing."""
    summary, explanation = (json.loads(db.artifact(analysis_id, name) or "{}") for name in ("summary", "explanation"))
    found = []
    for part, label in LABELS.items():
        found += [(label, item, part in ALWAYS) for item in summary.get(part, [])]
    for topic in explanation.get("topics", []):
        found += [(topic["name"], topic["in_short"], False)] if topic.get("in_short") else []
        for section in topic["sections"]:
            found += [(f"{topic['name']}: {section['heading']}", item, False) for item in section["paragraphs"]]

    statements = []
    for label, item, always in found:
        places = [Chunk(p["path"], "", "statement", p["start"], p["end"], "") for p in item["sources"] if p["start"]]
        if places:  # without lines there is nothing that an answer could cite
            text = f"{item['name']}: {item['text']}" if item.get("name") else item["text"]
            if label == LABELS["problem"] and not summary.get("problem_is_stated"):
                text = CONCLUDED + text
            statements.append(Statement(label, text, tuple(places[:MAX_PLACES]), always))
    return statements


def rank(statements: list[Statement], question: str) -> list[int]:
    """Search them by words, best first. A match in the label counts three times as much, so that a question about the
    steps finds all steps. A small table in memory is enough for about a hundred short texts."""
    words = key_words(question)
    if not words:
        return []
    table = sqlite3.connect(":memory:")
    try:
        table.execute("CREATE VIRTUAL TABLE words USING fts5(label, text, tokenize = 'porter unicode61')")
        texts = [(number, one.label, one.text) for number, one in enumerate(statements)]
        table.executemany("INSERT INTO words (rowid, label, text) VALUES (?, ?, ?)", texts)
        match = " OR ".join(f'"{word}"' for word in words)
        rows = table.execute("SELECT rowid FROM words WHERE words MATCH ? ORDER BY bm25(words, 3.0, 1.0)", (match,))
        return [row[0] for row in rows]
    finally:
        table.close()


def pick_statements(statements: list[Statement], question: str, max_tokens: int) -> list[Statement]:
    """Return what fits into the limit, in the order of the report, so that steps stay in their order."""
    first = [number for number, one in enumerate(statements) if one.always]
    chosen, used = set(), 0
    for number in [*first, *rank(statements, question)]:
        cost = estimate_tokens(statements[number].as_text()) + 10
        if number not in chosen and used + cost <= max_tokens:
            chosen.add(number)
            used += cost
    return [statements[number] for number in sorted(chosen)]


def describe_statements(statements: list[Statement]) -> str:
    groups = groupby(statements, key=lambda one: one.label)
    return "\n\n".join(f"{label}:\n" + "\n".join(one.as_text() for one in group) for label, group in groups)
