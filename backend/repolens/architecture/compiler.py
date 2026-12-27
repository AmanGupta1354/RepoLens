"""Writes the Mermaid text of a diagram.

This is the only place that writes Mermaid. Labels come from an LLM that has read a stranger's
code, so every character that could mean something to Mermaid or HTML becomes a numeric code.
"""

import unicodedata

from repolens.architecture.evidence import Arrow, Node

MAX_LABEL = 40
SAFE = set(" .-_/")


def clean(text: str, limit: int = MAX_LABEL) -> str:
    """Make one short line. Invisible characters go, because they can hide or reorder text."""
    text = "".join(c if unicodedata.category(c)[0] != "C" else " " for c in text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def escape(text: str) -> str:
    """Letters and digits of any language stay. Everything else, such as " or <, becomes #34; or #60;."""
    return "".join(c if c.isalnum() or c in SAFE else f"#{ord(c)};" for c in text)


def short_path(path: str) -> str:
    """The last two parts are enough to recognise a file. The end matters most, so cut the start."""
    short = "/".join(path.split("/")[-2:])
    return short if len(short) <= MAX_LABEL else "…" + short[1 - MAX_LABEL :]


def box(node: Node) -> str:
    lines = [clean(node.label), clean(short_path(node.path))]
    text = "<br/>".join(escape(line) for line in lines if line)  # the only markup, and it is ours
    return f'    {node.id}["{text}"]'


def compile_mermaid(nodes: list[Node], arrows: list[Arrow]) -> str:
    groups: dict[str, list[Node]] = {}
    for node in nodes:
        groups.setdefault(clean(node.group) or "Other", []).append(node)

    lines = ["flowchart TB"]
    for number, (name, members) in enumerate(groups.items(), start=1):
        boxes = [box(node) for node in members]
        if len(boxes) == 1:  # a frame around a single box says nothing
            lines += boxes
        else:
            lines += [f'  subgraph G{number}["{escape(name)}"]', *boxes, "  end"]
    for arrow in arrows:
        line = "-->" if arrow.exact else "-.->"
        label = escape(clean(arrow.label))
        lines.append(f"  {arrow.source} {line}" + (f'|"{label}"| ' if label else " ") + arrow.target)
    return "\n".join(lines) + "\n"
