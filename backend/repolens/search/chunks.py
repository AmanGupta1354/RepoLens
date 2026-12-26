"""Splits files into searchable pieces that follow the code: one per function or class.

A piece that is too long is cut at its least indented line, which is where a statement
starts. Nothing is ever cut after a fixed number of words.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from repolens.parsing.model import Symbol
from repolens.tokens import estimate_tokens

MAX_CHUNK_TOKENS = 600
MAX_LINE_CHARS = 1000  # longer lines are data, not code that someone would read
MAX_PLAIN_CHUNKS = 10  # for data and config files, where the first part says enough
HEADING = re.compile(r"#{1,6}\s")
CONTINUES = re.compile(r"\s*([)\]}>]|else\b|elif\b|except\b|finally\b|catch\b)")  # belongs to the lines before it


@dataclass(frozen=True)
class Chunk:
    path: str
    symbol: str  # qualname, or "" for code outside any function
    kind: str  # function, method, class, ..., module, doc or text
    start: int
    end: int
    text: str


def chunk_file(path: str, text: str, symbols: list[Symbol] | None) -> list[Chunk]:
    """symbols is None for files we do not parse, such as Markdown and JSON."""
    lines = [line[:MAX_LINE_CHARS] for line in text.removesuffix("\n").split("\n")]
    if symbols is not None:
        spans = list(code_spans(lines, 1, len(lines), "", "module", symbols, whole=False))
    elif path.lower().endswith((".md", ".mdx", ".rst", ".txt")):
        spans = list(document_spans(lines))
    else:
        spans = [(a, b, "", "text") for a, b in split_long(lines, 1, len(lines))][:MAX_PLAIN_CHUNKS]
    return [
        Chunk(path, symbol, kind, start, end, "\n".join(lines[start - 1 : end]))
        for start, end, symbol, kind in spans
        if any(re.search(r"\w", line) for line in lines[start - 1 : end])
    ]


def tokens_in(lines: list[str], start: int, end: int) -> int:
    return estimate_tokens("\n".join(lines[start - 1 : end]))


def code_spans(
    lines: list[str], start: int, end: int, owner: str, kind: str, inside: list[Symbol], whole: bool = True
) -> Iterator[tuple[int, int, str, str]]:
    """Cover start..end exactly once. A small function or class stays whole. A big one is opened up."""
    if whole and tokens_in(lines, start, end) <= MAX_CHUNK_TOKENS:
        yield start, end, owner, kind
        return
    position = start
    for symbol in sorted(inside, key=lambda s: (s.start, -s.end)):
        if symbol.start < position or symbol.end > end:
            continue  # nested in the one before, so handled there
        for a, b in split_long(lines, position, symbol.start - 1):
            yield a, b, owner, kind
        children = [s for s in inside if s is not symbol and symbol.start <= s.start and s.end <= symbol.end]
        # One-line helpers inside a big function would only add noise as separate pieces.
        children = [s for s in children if s.end > s.start and (s.start, s.end) != (symbol.start, symbol.end)]
        yield from code_spans(lines, symbol.start, symbol.end, symbol.qualname, symbol.kind, children)
        position = symbol.end + 1
    for a, b in split_long(lines, position, end):
        yield a, b, owner, kind


def document_spans(lines: list[str]) -> Iterator[tuple[int, int, str, str]]:
    """One piece per section. The heading becomes its name."""
    in_code, starts = False, [1]
    for number, line in enumerate(lines, start=1):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        elif HEADING.match(line) and not in_code and number > 1:
            starts.append(number)
    for start, following in zip(starts, [*starts[1:], len(lines) + 1]):
        title = lines[start - 1].lstrip("# ").strip()[:80] if HEADING.match(lines[start - 1]) else ""
        for a, b in split_long(lines, start, following - 1):
            yield a, b, title, "doc"


def split_long(lines: list[str], start: int, end: int) -> Iterator[tuple[int, int]]:
    while start <= end:
        last, used = start, len(lines[start - 1])
        while last < end and used + len(lines[last]) < MAX_CHUNK_TOKENS * 4:
            used += len(lines[last]) + 1
            last += 1
        if last < end:
            last = best_cut(lines, start, last)
        yield start, last
        start = last + 1


def best_cut(lines: list[str], start: int, last: int) -> int:
    """Return the last line before the best place to cut, searching the second half of the piece."""
    options = []
    for following in range(start + (last - start) // 2 + 1, last + 2):
        line = lines[following - 1]
        if line.strip() and not CONTINUES.match(line):
            options.append((len(line) - len(line.lstrip()), -following))
    return -min(options)[1] - 1 if options else last
