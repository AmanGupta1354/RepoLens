"""Turns the file IDs that an LLM cites back into real places in the code, and finds names that it made up."""

import posixpath
import re
from dataclasses import dataclass
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

CODE_NAME = re.compile(r"`([^`\n]+)`")
WORD = re.compile(r"[^\W\d]\w{2,}")
SNAKE_CASE = re.compile(r"\w+_\w+")  # surely a code name, even without backticks
FILE_ID = re.compile(r"`?\b([FD]\d+)\b`?(?![ -](?:score|measure))")  # but the F1 score is no file
CITED = r"`?[FD]\d+(?::[\d-]+)?`?"
CITATION = re.compile(rf"\s*(?:\[{CITED}(?:[,;] *{CITED})*\]|\({CITED}(?:[,;] *{CITED})*\))")  # [F3:1-9, F4] or (F3)
JSON_INSIDE = re.compile(r'"sources"\s*:\s*\[')


def without_json(text: str) -> str:
    """Seen live: a model wrote the rest of its answer into the first text. The router then asks it to correct that."""
    if JSON_INSIDE.search(text):
        raise ValueError("this text contains JSON. End the text with a double quote, and begin a new entry")
    return text


ModelText = Annotated[str, AfterValidator(without_json)]


class Source(BaseModel):
    """What the LLM writes."""

    file: str = Field(description="A file ID you were given, such as F3 or D1")
    start: int | None = None
    end: int | None = None


@dataclass(frozen=True)
class Place:
    """What the user can click."""

    path: str
    start: int | None = None
    end: int | None = None


def count_lines(text: str) -> int:
    """A line break at the end of a file ends its last line. It does not start another one."""
    return text.count("\n") + (text[-1:] not in ("", "\n"))


def find_path(name: str, paths_by_id: dict[str, str]) -> str | None:
    """Accept a file ID, or the exact path of a file with an ID, because models sometimes write that instead."""
    name = name.strip("[]` ")
    if name in paths_by_id:
        return paths_by_id[name]
    return name if name in paths_by_id.values() else None


def has_only_real_names(text: str, shown: str) -> bool:
    """Every code name must be somewhere in what the model was shown."""
    words = [word for name in CODE_NAME.findall(text) for word in WORD.findall(name)]
    shown = shown.lower()  # a name can start a sentence
    return all(word.lower() in shown for word in [*words, *SNAKE_CASE.findall(text)])


def name_files(text: str, paths_by_id: dict[str, str]) -> str:
    """Write file names instead of IDs, because no reader knows F3. Sources inside a sentence go, because they stand beside it."""

    def name(found: re.Match) -> str:
        path = paths_by_id.get(found[1])
        return f"`{posixpath.basename(path)}`" if path else found[0]

    return FILE_ID.sub(name, CITATION.sub("", text)).strip()


class SourceBook:
    def __init__(self, paths_by_id: dict[str, str], line_counts: dict[str, int]):
        self.paths_by_id, self.line_counts = paths_by_id, line_counts

    def check(self, sources: list[Source]) -> list[Place]:
        """Keep only sources that exist. A file with impossible line numbers is cited without lines."""
        places = []
        for source in sources:
            path = find_path(source.file, self.paths_by_id)
            if path is None:
                continue
            start, end = source.start, source.end or source.start
            real = start is not None and 1 <= start <= end <= self.line_counts[path]
            place = Place(path, start, end) if real else Place(path)
            if place not in places:
                places.append(place)
        return places
