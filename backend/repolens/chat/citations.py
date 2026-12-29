"""Checks the citations in a chat answer against the code the model was actually shown."""

import re

from repolens.search.chunks import Chunk

# The inner group allows a path such as app/[id]/page.tsx.
BRACKETS = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\])*?\d(?:[^\[\]\n]|\[[^\[\]\n]*\])*)\]")
DASH = "[-\u2010-\u2015]"
ONE = re.compile(rf"\s*`?(?:([^\s`:,;][^`:,;]*?)`?\s*:)?\s*L?(\d+)(?:\s*{DASH}\s*L?(\d+))?`?\s*(?:\([^()]*\)\s*)?")  # maybe with a note behind it
UNFINISHED = re.compile(r"\s*\[[^\[\]\n]*[./][^\[\]\n]*$")  # the answer ended inside a citation
REMOVED = "\0"
MARKER = "\u27e6{}\u27e7"  # ⟦1⟧ does not appear in code, unlike [1]
MARKERS = re.compile(r"[ \t]*\u27e6\d*\u27e7")


def check_citations(answer: str, shown: list[Chunk]) -> tuple[str, list[dict]]:
    """Replace real citations with ⟦1⟧, ⟦2⟧... and remove invented ones. Returns (text, citations)."""
    citations: list[dict] = []
    answer = re.sub(r"[\u27e6\u27e7\0]", "", answer).replace("\u3010", "[").replace("\u3011", "]")
    answer = UNFINISHED.sub("", answer)
    for chunk in shown:  # models often copy the whole header, [app.py (main):3-9] or only [app.py (main)]
        header = f"{chunk.path} ({chunk.symbol})"
        answer = answer.replace(f"[{header}]", f"[{chunk.path}:{chunk.start}-{chunk.end}]")
        answer = answer.replace(f"{header}:", f"{chunk.path}:")

    def replace(match: re.Match) -> str:
        markers, path, is_citation = [], None, False
        for part in re.split(r"[,;]", match.group(1)):
            one = ONE.fullmatch(part)
            if one is None:
                continue
            path = one.group(1) or path  # in [a.py:1-5, 9] the second part means the same file
            if path is None:
                continue
            place = locate(path, int(one.group(2)), int(one.group(3) or one.group(2)), shown)
            is_citation = is_citation or bool(place) or "/" in path or "." in path
            if place:
                if place not in citations:
                    citations.append(place)
                markers.append(MARKER.format(citations.index(place) + 1))
        # Other text in brackets, such as the slice [1:2], stays as it was.
        return ("".join(markers) or REMOVED) if is_citation else match.group(0)

    # The space before a removed citation goes too. All other spaces stay: "venv .venv" is a command.
    return re.sub(rf"[ \t]*{REMOVED}", "", BRACKETS.sub(replace, answer)).strip(), citations


def locate(path: str, start: int, end: int, shown: list[Chunk]) -> dict | None:
    """Return the part of the citation that the model really saw, or None."""
    paths = {chunk.path for chunk in shown}
    if path not in paths:
        endings = [p for p in paths if p.endswith("/" + path)]  # models sometimes shorten a path
        if len(endings) != 1:
            return None
        path = endings[0]
    seen = {n for c in shown if c.path == path for n in range(c.start, c.end + 1)}
    lines = sorted(n for n in range(start, min(end, start + 2000) + 1) if n in seen)
    return {"path": path, "start": lines[0], "end": lines[-1]} if lines else None
