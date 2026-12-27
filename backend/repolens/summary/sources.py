"""Gives files short IDs for the LLM, and turns the IDs it cites back into real places in the code."""

from dataclasses import dataclass

from pydantic import BaseModel, Field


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
