"""Asks an LLM which files and links explain the system, then checks its answer against the code."""

import logging
from collections import defaultdict
from dataclasses import asdict

from repolens.architecture.compiler import clean, compile_mermaid
from repolens.architecture.evidence import Proposal, check_components, check_connections
from repolens.llm.budget import Budget
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import LlmRequest, LlmRouter
from repolens.parsing.graph import Edge, is_test
from repolens.tokens import estimate_tokens

log = logging.getLogger("repolens.architecture")

LINK_TOKENS = 4000
MAX_DETAILS = 3


class DiagramRejected(Exception):
    pass


def list_links(ids: dict[str, str], edges: list[Edge]) -> str:
    """Describe the links between files, most important files first. Tests are left out."""
    details: dict[tuple[str, str], list[str]] = defaultdict(list)
    for edge in edges:
        if edge.src == edge.dst or edge.src not in ids or edge.dst not in ids or is_test(edge.src) or is_test(edge.dst):
            continue
        words = {"import": "imports it", "call": f"calls {edge.dst_symbol}", "http": f"requests {edge.detail}"}
        details[edge.src, edge.dst].append(words[edge.kind])

    number = {path: i for i, path in enumerate(ids)}  # ids are in order of importance
    lines, used = [], 0
    for source, target in sorted(details, key=lambda pair: max(number[pair[0]], number[pair[1]])):
        # "imports it" says the least, so it comes last.
        words = sorted(dict.fromkeys(details[source, target]), key=lambda text: text == "imports it")
        line = f"{ids[source]} -> {ids[target]}: {', '.join(words[:MAX_DETAILS])}"
        used += estimate_tokens(line + "\n")
        if used > LINK_TOKENS:
            break
        lines.append(line)
    return "\n".join(lines)


def draw_architecture(
    router: LlmRouter, budget: Budget, repo_map: str, links: str, ids: dict[str, str], edges: list[Edge]
) -> tuple[dict, int, int]:
    """Return the checked diagram, how many arrows are not in the code, and how many real ones miss a box."""
    prompt = load_prompt("architecture")
    user = (
        f"File index:\n{wrap_untrusted(repo_map)}\n\nLinks found in the code:\n{wrap_untrusted(links)}\n\n"
        "Now choose the components and connections for the diagram."
    )
    request = LlmRequest("architect", prompt.version, prompt.text, user, schema=Proposal, max_output_tokens=4000)
    proposal: Proposal = router.ask(request, budget).data

    paths_by_id = {file_id: path for path, file_id in ids.items()}
    nodes = check_components(proposal.components, paths_by_id)
    arrows, not_in_code, without_box = check_connections(proposal.connections, nodes, paths_by_id, edges)
    for reason, dropped in (("not in the code", not_in_code), ("to or from a file that is not drawn", without_box)):
        if dropped:
            log.warning("Dropped %d arrows %s: %s", len(dropped), reason, clean("; ".join(dropped), 2000))
    if not arrows:
        raise DiagramRejected("None of the arrows the model proposed exists in the code, so there is no diagram.")
    # A box without arrows would wrongly suggest that nothing uses the file.
    connected = {end for arrow in arrows for end in (arrow.source, arrow.target)}
    nodes = [node for node in nodes if node.id in connected]
    return {
        "mermaid": compile_mermaid(nodes, arrows),
        "nodes": [asdict(node) | {"label": clean(node.label), "group": clean(node.group)} for node in nodes],
        "arrows": [asdict(arrow) | {"label": clean(arrow.label)} for arrow in arrows],
    }, len(not_in_code), len(without_box)
