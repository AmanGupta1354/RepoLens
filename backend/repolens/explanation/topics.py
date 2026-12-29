"""The chapters of the detailed explanation, and the code that belongs to each one.

The model that writes about a topic sees the code of its files, not a summary of it.
"""

import posixpath
from collections import Counter
from dataclasses import dataclass

from repolens.parsing.graph import Edge, is_test
from repolens.review.groups import Excerpt, number_lines
from repolens.tokens import estimate_tokens

MAX_TOPICS = 7  # one model call each
TOPIC_TOKENS = 16_000  # with more code per call, the texts became shorter and not better


@dataclass(frozen=True)
class Topic:
    name: str
    paths: tuple[str, ...]
    question: str = ""  # what the reader wants to know


def topics_from_folders(ranked: list[str]) -> list[Topic]:
    """Used when no model could plan the chapters: the folders of the most important files."""
    folders: dict[str, tuple[str, ...]] = {}
    for path in ranked:
        name = posixpath.dirname(path) or "Main folder"
        if not is_test(path) and (name in folders or len(folders) < MAX_TOPICS):
            folders[name] = (*folders.get(name, ()), path)
    return [Topic(name, paths) for name, paths in folders.items()]


def choose_code(
    topics: list[Topic], ranked: list[str], edges: list[Edge], texts: dict[str, str]
) -> list[list[Excerpt]]:
    """Return the code of each topic: its own files first, then linked files, as long as there is space."""
    chosen: list[dict[str, Excerpt]] = [{} for _ in topics]
    room = [TOPIC_TOKENS] * len(topics)
    home: dict[str, int] = {}  # file -> number of its topic

    def add(path: str, topic: int, limit: int) -> None:
        excerpt = Excerpt(path, *number_lines(texts[path], limit))
        room[topic] -= estimate_tokens(excerpt.text)
        chosen[topic][path], home[path] = excerpt, topic

    for number, topic in enumerate(topics):
        # Small files first: what they leave over goes to the large ones, and no file is left out.
        paths = sorted((path for path in topic.paths if texts[path].strip()), key=lambda path: len(texts[path]))
        for done, path in enumerate(paths):
            add(path, number, max(1, room[number]) // (len(paths) - done))

    for path in ranked:
        if path in home or is_test(path) or not texts[path].strip():
            continue
        linked = Counter(home[other] for other in neighbours(path, edges) if other in home)
        size = estimate_tokens(number_lines(texts[path], TOPIC_TOKENS)[0])
        for number, _ in linked.most_common(1):
            if size <= room[number]:
                add(path, number, room[number])
    by_importance = [[files[path] for path in ranked if path in files] for files in chosen]
    return [sorted(files, key=lambda one: one.path not in t.paths) for t, files in zip(topics, by_importance)]


def neighbours(path: str, edges: list[Edge]) -> list[str]:
    return [e.dst if e.src == path else e.src for e in edges if path in (e.src, e.dst) and e.src != e.dst]
