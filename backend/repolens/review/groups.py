"""Chooses which files the model reviews, and which of them it sees together.

A bug often sits between two files, so each group starts with the most important file that is
left and adds the files most closely linked to it, until the group is full.
"""

from collections import Counter
from dataclasses import dataclass

from repolens.parsing.graph import Edge, is_test
from repolens.tokens import estimate_tokens

MAX_GROUPS = 12
TOKENS_PER_GROUP = 8_000  # with more code in one call, the model overlooks more
TOKENS_PER_FILE = 12_000  # a longer file than a group gets a group of its own, up to here
MAX_OUTSIDE = 25  # functions of other files that are described to the model


@dataclass(frozen=True)
class Excerpt:
    path: str
    text: str  # numbered lines
    complete: bool


def number_lines(text: str, limit: int) -> tuple[str, bool]:
    """Return numbered lines up to the token limit, and whether that is the whole file."""
    lines, used = [], 0
    for number, line in enumerate(text.rstrip().split("\n"), start=1):
        numbered = f"{number}| {line}"
        used += estimate_tokens(numbered + "\n")
        if used > limit and lines:
            return "\n".join(lines), False
        lines.append(numbered)
    return "\n".join(lines), True


def make_groups(ranked: list[str], edges: list[Edge], texts: dict[str, str]) -> tuple[list[list[Excerpt]], list[str]]:
    """Return the groups, most important first, and the files that did not fit. Tests are not reviewed."""
    excerpts = {}
    for path in ranked:
        if not is_test(path) and texts[path].strip():
            excerpts[path] = Excerpt(path, *number_lines(texts[path], TOKENS_PER_FILE))
    cost = {path: estimate_tokens(e.text) + 20 for path, e in excerpts.items()}
    links: dict[str, Counter[str]] = {path: Counter() for path in excerpts}
    for edge in edges:
        if edge.src != edge.dst and edge.src in excerpts and edge.dst in excerpts:
            links[edge.src][edge.dst] += 1
            links[edge.dst][edge.src] += 1

    waiting = list(excerpts)  # in order of importance
    groups = []
    while waiting and len(groups) < MAX_GROUPS:
        first = waiting.pop(0)
        group, used, near = [first], cost[first], Counter(links[first])
        while True:
            fitting = [path for path in waiting if used + cost[path] <= TOKENS_PER_GROUP]
            if not fitting:
                break
            best = max(fitting, key=lambda path: near[path])  # max keeps the first, so importance decides a tie
            waiting.remove(best)
            group.append(best)
            used += cost[best]
            near.update(links[best])
        groups.append([excerpts[path] for path in group])
    return groups, waiting


def describe_outside(
    group: list[Excerpt], edges: list[Edge], starts: dict[tuple[str, str], int], texts: dict[str, str]
) -> str:
    """Show the first line of functions that the group calls in other files, so the model need not guess them."""
    inside = {excerpt.path for excerpt in group}
    lines = {}
    for edge in edges:
        start = starts.get((edge.dst, edge.dst_symbol))
        if edge.kind == "call" and edge.src in inside and edge.dst not in inside and start:
            signature = texts[edge.dst].split("\n")[start - 1].strip()[:200]
            lines[f"{edge.dst}:{start} {signature}"] = None
    return "\n".join(list(lines)[:MAX_OUTSIDE])
