"""Chooses the code that the verifier sees: the file of the finding, and the functions around it in other files.

Whether something can go wrong often depends on who calls a function and with what, so callers matter most.
"""

from dataclasses import dataclass

from repolens.parsing.graph import Edge, is_test
from repolens.parsing.model import FileFacts, Symbol
from repolens.review.finding import Finding
from repolens.tokens import estimate_tokens

FILE_TOKENS = 10_000
FUNCTION_TOKENS = 1_500
MAX_FUNCTIONS = 6
LINES_AROUND = 10  # shown around a call that is not inside a function


@dataclass(frozen=True)
class Shown:
    path: str
    start: int
    end: int
    text: str  # numbered lines
    why: str


def number(lines: list[str], start: int, end: int) -> str:
    return "\n".join(f"{n}| {lines[n - 1]}" for n in range(start, end + 1))


def show_around(text: str, start: int, end: int, limit: int) -> tuple[int, int]:
    """Grow from the given lines in both directions until the limit. A normal file fits completely."""
    lines = text.rstrip().split("\n")
    first, last = start, min(end, len(lines))
    used = estimate_tokens(number(lines, first, last))
    while first > 1 or last < len(lines):
        above = f"{first - 1}| {lines[first - 2]}\n" if first > 1 else ""
        below = f"{last + 1}| {lines[last]}\n" if last < len(lines) else ""
        used += estimate_tokens(above) + estimate_tokens(below)
        if used > limit:
            break
        first, last = first - bool(above), last + bool(below)
    return first, last


def function_at(facts: FileFacts | None, line: int) -> Symbol | None:
    """The smallest function around a line."""
    symbols = facts.symbols if facts else []
    around = [s for s in symbols if s.start <= line <= s.end and s.kind in ("function", "method")]
    return min(around, key=lambda s: s.end - s.start, default=None)


def choose_code(finding: Finding, facts: dict[str, FileFacts], edges: list[Edge], texts: dict[str, str]) -> list[Shown]:
    text = texts[finding.path]
    first, last = show_around(text, finding.start, finding.end, FILE_TOKENS)
    shown = [Shown(finding.path, first, last, number(text.split("\n"), first, last), "the reported file")]
    here = function_at(facts.get(finding.path), finding.start)
    if here is None:
        return shown

    links = [edge for edge in edges if edge.kind != "import"]
    callers = [
        (e.src, e.src_symbol, e.line, f"calls {here.name}")
        for e in links
        if (e.dst, e.dst_symbol) == (here.path, here.qualname)
    ]
    called = [
        (e.dst, e.dst_symbol, 0, f"called by {here.name}")
        for e in links
        if (e.src, e.src_symbol) == (here.path, here.qualname)
    ]
    symbols = {(s.path, s.qualname): s for fact in facts.values() for s in fact.symbols}
    for path, name, line, why in [*callers, *called]:
        if len(shown) > MAX_FUNCTIONS:
            break
        symbol = symbols.get((path, name))
        lines = texts[path].rstrip().split("\n")
        if symbol:
            start, end = symbol.start, symbol.end
        elif line:
            start, end = max(1, line - LINES_AROUND), min(len(lines), line + LINES_AROUND)
        else:
            continue
        if is_test(path) or any(s.path == path and s.start <= start and end <= s.end for s in shown):
            continue
        while end > start and estimate_tokens(number(lines, start, end)) > FUNCTION_TOKENS:
            end = start + (end - start) // 2  # a very long function is cut, not left out
        shown.append(Shown(path, start, end, number(lines, start, end), why))
    return shown
