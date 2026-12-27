"""Keeps only the boxes and arrows that the code really contains.

The LLM proposes a diagram. This module compares it with the dependency graph, which was
built by reading the code. An arrow stays only if the first file imports, calls or requests
the second one.
"""

from collections import defaultdict
from dataclasses import dataclass

from pydantic import BaseModel, Field

from repolens.parsing.graph import Edge
from repolens.summary.sources import find_path

MAX_NODES = 25
MAX_ARROWS = 40
MAX_EVIDENCE = 3  # places shown for each arrow
CLEAREST_FIRST = ["http", "call", "import"]


class Component(BaseModel):
    """What the LLM writes."""

    file: str = Field(description="The file ID you were given, such as F3")
    label: str
    group: str


class Connection(BaseModel):
    source: str = Field(description="ID of the file that uses the other one")
    target: str = Field(description="ID of the file that is used")
    label: str = ""


class Proposal(BaseModel):
    components: list[Component] = Field(min_length=2)
    connections: list[Connection] = Field(min_length=1)


@dataclass(frozen=True)
class Node:
    """What is drawn."""

    id: str
    path: str
    label: str
    group: str


@dataclass(frozen=True)
class Arrow:
    source: str  # node id
    target: str
    label: str
    exact: bool  # False means matched by name only, and drawn as a dashed line
    evidence: tuple[Edge, ...]


def check_components(components: list[Component], paths_by_id: dict[str, str]) -> list[Node]:
    ids_by_path = {path: file_id for file_id, path in paths_by_id.items()}
    nodes: dict[str, Node] = {}
    for item in components:
        path = find_path(item.file, paths_by_id)
        if path and path not in nodes:
            nodes[path] = Node(ids_by_path[path], path, item.label, item.group)
    return list(nodes.values())[:MAX_NODES]


def check_connections(
    connections: list[Connection], nodes: list[Node], paths_by_id: dict[str, str], edges: list[Edge]
) -> tuple[list[Arrow], list[str], list[str]]:
    """Return the arrows to draw, then the ones that are not in the code, then the real ones that miss a box."""
    found = defaultdict(list)
    for edge in edges:
        found[edge.src, edge.dst].append(edge)
    id_of = {node.path: node.id for node in nodes}

    arrows: dict[tuple[str, str], Arrow] = {}
    not_in_code, without_box = [], []
    for item in connections:
        source, target = find_path(item.source, paths_by_id), find_path(item.target, paths_by_id)
        evidence = sorted(
            found.get((source, target), []),
            key=lambda e: (not e.exact, CLEAREST_FIRST.index(e.kind), e.line),
        )
        evidence = list({e.line: e for e in reversed(evidence)}.values())[::-1]  # the clearest one of each line
        if source == target or not evidence:
            not_in_code.append(f"{source or item.source} -> {target or item.target}")
        elif source not in id_of or target not in id_of:
            without_box.append(f"{source} -> {target}")
        elif (source, target) not in arrows:
            arrows[source, target] = Arrow(
                id_of[source], id_of[target], item.label, evidence[0].exact, tuple(evidence[:MAX_EVIDENCE])
            )
    return list(arrows.values())[:MAX_ARROWS], not_in_code, without_box
