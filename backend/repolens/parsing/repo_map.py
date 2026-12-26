"""Writes a compact index of the repo. LLM stages read this instead of all the source."""

from collections import defaultdict

from repolens.parsing.graph import Edge, FullRoute, RankedFile
from repolens.parsing.model import FileFacts
from repolens.tokens import estimate_tokens

MAX_SYMBOLS = 12
MAX_LINKS = 8


def assign_file_ids(ranked: list[RankedFile]) -> dict[str, str]:
    """F1 is the most important file. LLMs refer to files by these IDs, so they cannot invent paths."""
    return {file.path: f"F{i}" for i, file in enumerate(ranked, start=1)}


def build_repo_map(
    ranked: list[RankedFile],
    facts: dict[str, FileFacts],
    edges: list[Edge],
    routes: list[FullRoute],
    max_tokens: int = 5000,
    notes: dict[str, str] | None = None,
) -> str:
    ids = assign_file_ids(ranked)
    uses, used_by = defaultdict(set), defaultdict(set)
    for edge in edges:
        if edge.src != edge.dst and edge.src in ids and edge.dst in ids:
            uses[edge.src].add(ids[edge.dst])
            used_by[edge.dst].add(ids[edge.src])
    routes_in = defaultdict(list)
    for route in routes:
        routes_in[route.path].append(f"{route.method} {route.url}")

    blocks, used = [], 0
    for file in ranked:
        symbols = [s for s in facts[file.path].symbols if s.qualname.count(".") <= (s.kind == "method")]
        lines = [f"{ids[file.path]} {file.path}" + (f" [{'; '.join(file.reasons)}]" if file.reasons else "")]
        if notes and file.path in notes:
            lines.append(f"  note: {notes[file.path]}")
        if symbols:
            shown = ", ".join(f"{s.qualname}:{s.start}-{s.end}" for s in symbols[:MAX_SYMBOLS])
            lines.append(f"  defines: {shown}" + more(symbols, MAX_SYMBOLS))
        for label, items in (
            ("routes", routes_in[file.path]),
            ("uses", sorted(uses[file.path], key=id_number)),
            ("used by", sorted(used_by[file.path], key=id_number)),
        ):
            if items:
                lines.append(f"  {label}: {', '.join(items[:MAX_LINKS])}" + more(items, MAX_LINKS))
        block = "\n".join(lines)
        cost = estimate_tokens(block + "\n")
        if used + cost > max_tokens - 20:  # keep room for the closing line
            break
        blocks.append(block)
        used += cost
    if len(blocks) < len(ranked):
        blocks.append(f"({len(ranked) - len(blocks)} less important files are not shown)")
    return "\n".join(blocks)


def id_number(file_id: str) -> int:
    return int(file_id[1:])


def more(items: list, limit: int) -> str:
    return f" and {len(items) - limit} more" if len(items) > limit else ""
