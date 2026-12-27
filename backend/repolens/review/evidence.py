"""The evidence gate. A finding stays only if every line it quotes is in the file, word for word, at the line it names."""

import re
from dataclasses import replace

from repolens.review.finding import MODEL, SEVERITIES, Finding

MAX_LINES = 12  # a longer passage points at nothing in particular
NUMBERED = re.compile(r"\s*(\d+)\| ?(.*)", re.DOTALL)  # a line as the model sees it, such as "12|     total = price"


class NoEvidence(Exception):
    """Why a finding was dropped."""


def check_quote(quote: list[str], text: str) -> tuple[int, int]:
    """Compare each quoted line with the file, and return the first and last line. Only spaces at the end may differ."""
    lines = text.split("\n")
    numbers = []
    for entry in (line for text in quote for line in text.split("\n")):  # some models put all lines into one text
        numbered = NUMBERED.fullmatch(entry)
        if numbered is None:
            raise NoEvidence("a quoted line has no line number")
        number, words = int(numbered[1]), numbered[2]
        if not 1 <= number <= len(lines):
            raise NoEvidence("a quoted line does not exist")
        real = lines[number - 1].rstrip()
        # Models sometimes escape quote marks twice in JSON. Undoing that must still give the exact line.
        if real not in (words.rstrip(), words.rstrip().replace('\\"', '"')):
            raise NoEvidence("the quote does not match the file")
        if words.strip():  # an empty line proves nothing
            numbers.append(number)
    if not numbers:
        raise NoEvidence("there is no quote")
    first, last = min(numbers), max(numbers)
    return (first, last) if last - first < MAX_LINES else (numbers[0], numbers[0])


def copy_lines(text: str, start: int, end: int) -> str:
    return "\n".join(line.rstrip() for line in text.split("\n")[start - 1 : end])


def is_real(finding: Finding, texts: dict[str, str]) -> bool:
    """The last check before a finding is shown, for models and scanners alike."""
    if finding.path not in texts or not finding.quote.strip():
        return False
    inside = 1 <= finding.start <= finding.end <= len(texts[finding.path].split("\n"))
    return inside and finding.quote == copy_lines(texts[finding.path], finding.start, finding.end)


def same_problem(a: Finding, b: Finding) -> bool:
    """Overlapping lines about the same thing. A model says what it means, so two of its findings must agree on the kind."""
    alike = a.kind == b.kind if a.model and b.model else a.label == b.label
    return alike and a.path == b.path and a.start <= b.end and b.start <= a.end


def merge(findings: list[Finding]) -> list[Finding]:
    """Join findings about the same lines, worst first. A model explains more than a scanner, so its text wins."""
    kept: list[Finding] = []
    order = sorted(findings, key=lambda f: (SEVERITIES.index(f.severity), f.sources[0].by != MODEL, f.path, f.start))
    for finding in order:
        twin = next((i for i, other in enumerate(kept) if same_problem(other, finding)), None)
        if twin is None:
            kept.append(finding)
            continue
        other = kept[twin]
        best = finding if finding.model and not other.model else other
        sources = {}
        for source in best.sources + other.sources + finding.sources:
            sources.setdefault(source.by, source)  # name each one once
        # The findings are sorted, so the other one has the worse severity.
        kept[twin] = replace(best, severity=other.severity, sources=tuple(sources.values()))
    return kept
