"""Asks a model to review the most important files, and keeps only findings with a real quote.

A model that is only asked for problems skims the code. So it must first write down, for every function, what it
should do and what its lines really do. We do not use that list: writing it makes the model read each function.
"""

import logging
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import load_prompt, read_prompt_file, wrap_untrusted
from repolens.llm.router import AllModelsFailed, LlmReply, LlmRequest, LlmRouter
from repolens.parsing.graph import Edge
from repolens.parsing.model import FileFacts
from repolens.review.evidence import NoEvidence, check_quote, copy_lines
from repolens.review.finding import KINDS, MODEL, SEVERITIES, Finding, Source
from repolens.review.groups import Excerpt, describe_outside, make_groups
from repolens.summary.sources import find_path

log = logging.getLogger("repolens.review")

CALLS_FOR_CHECKS = 10  # the second look must leave these for the second model
PARALLEL_CALLS = 5
MAX_WAIT_SECONDS = 150  # better a later review than one by a weaker model


class ProposedFinding(BaseModel):
    """What the model writes."""

    file: str = Field(description="The file ID you were given, such as F3")
    # Few lines, because long quotes are rarely copied without a mistake. Only the schema that the model gets has the limit.
    quote: list[str] = Field(
        description="Lines copied as they are shown, with their numbers",
        json_schema_extra={"minItems": 1, "maxItems": 3},
    )
    kind: str = Field(description="bug, security or design")
    severity: str = Field(description="high, medium or low")
    title: str
    explanation: str
    suggestion: str = ""


class Compared(BaseModel):
    name: str
    promise: str
    does: str
    same: bool


class Tried(BaseModel):
    name: str
    example: str
    should: str
    gives: str
    same: bool


# The functions come first, because a model writes the fields in this order.
class ComparedCode(BaseModel):
    functions: list[Compared] = []
    findings: list[ProposedFinding]


class TriedCode(BaseModel):
    functions: list[Tried] = []
    findings: list[ProposedFinding]


# Two ways to read the same code. They find different problems.
WAYS = {"review_compare": ComparedCode, "review_example": TriedCode}


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    reviewed: list[str] = field(default_factory=list)
    partly_reviewed: list[str] = field(default_factory=list)  # long files, of which the model saw the beginning
    not_reviewed: list[str] = field(default_factory=list)
    dropped: Counter[str] = field(default_factory=Counter)  # why -> how many
    problem: str | None = None


def to_finding(item: ProposedFinding, path: str, text: str, model: str) -> Finding:
    """Raises NoEvidence when the quote is not real. The text we show is copied from the file, not from the model."""
    start, end = check_quote(item.quote, text)
    kind, severity = item.kind.strip().lower(), item.severity.strip().lower()
    title = " ".join(item.title.split())[:160]
    return Finding(
        path=path,
        start=start,
        end=end,
        quote=copy_lines(text, start, end),
        kind=kind if kind in KINDS else "bug",
        severity=severity if severity in SEVERITIES else "high" if severity == "critical" else "medium",
        title=title,
        explanation=" ".join(item.explanation.split()),
        sources=(Source(MODEL, title),),
        suggestion=" ".join(item.suggestion.split()),
        model=model,
    )


def write_request(
    group: list[Excerpt], way: str, ids: dict[str, str], outside: str, hits: Iterable[Finding]
) -> LlmRequest:
    prompt = load_prompt("review")
    number, how_to_read = read_prompt_file(way)
    code = "\n\n".join(
        f"=== {ids[e.path]} {e.path}{'' if e.complete else ' (beginning only)'} ===\n{e.text}" for e in group
    )
    reports = "\n".join(f"{ids[h.path]}:{h.start} {h.sources[0].by}: {h.explanation}" for h in hits if h.path in ids)
    user = (
        f"Files to review:\n{wrap_untrusted(code)}\n\n"
        f"Functions they call in other files:\n{wrap_untrusted(outside or 'none')}\n\n"
        f"Scanner reports about these files:\n{wrap_untrusted(reports or 'none')}\n\n"
        "Now go through every function of these files, and then report what is wrong."
    )
    version, system = f"{way}-{number}+{prompt.version}", f"{how_to_read}\n\n{prompt.text}"
    return LlmRequest("reviewer", version, system, user, schema=WAYS[way], max_output_tokens=8000, max_wait=MAX_WAIT_SECONDS)


def review_code(
    router: LlmRouter,
    budget: Budget,
    ids: dict[str, str],
    facts: dict[str, FileFacts],
    edges: list[Edge],
    texts: dict[str, str],
    scanned: list[Finding],
) -> Review:
    """ids must be in order of importance."""
    groups, left_out = make_groups(list(ids), edges, texts)
    starts = {(symbol.path, symbol.qualname): symbol.start for fact in facts.values() for symbol in fact.symbols}
    review = Review(not_reviewed=left_out)
    seen: dict[str, bool] = {}  # path -> the model saw all of it

    def ask(way: str, group: list[Excerpt]) -> LlmReply:
        inside = {excerpt.path for excerpt in group}
        hits = [finding for finding in scanned if finding.path in inside]
        outside = describe_outside(group, edges, starts, texts)
        return router.ask(write_request(group, way, ids, outside, hits), budget)

    def read(way: str, some: list[list[Excerpt]]) -> None:
        with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
            for group, answer in [(group, pool.submit(ask, way, group)) for group in some]:
                try:
                    reply = answer.result()
                except (AllModelsFailed, BudgetExhausted) as error:
                    review.problem = str(error)
                    continue
                seen.update({excerpt.path: excerpt.complete for excerpt in group})
                paths = {ids[excerpt.path]: excerpt.path for excerpt in group}
                for item in reply.data.findings:
                    keep_or_drop(review, item, find_path(item.file, paths), reply.model, texts)

    # Everything is read once. Then the most important groups get a second look, if enough calls are left.
    read("review_compare", groups)
    read("review_example", groups[: max(0, budget.left - CALLS_FOR_CHECKS)])
    review.reviewed = [path for path in ids if seen.get(path) is True]
    review.partly_reviewed = [path for path in ids if seen.get(path) is False]
    review.not_reviewed += [e.path for group in groups for e in group if e.path not in seen]
    return review


def keep_or_drop(review: Review, item: ProposedFinding, path: str | None, model: str, texts: dict[str, str]) -> None:
    try:
        if path is None:
            raise NoEvidence("the model was not shown that file")
        review.findings.append(to_finding(item, path, texts[path], model))
    except NoEvidence as reason:
        review.dropped[str(reason)] += 1
        log.warning("Dropped a finding in %s: %s", ascii((path or item.file)[:200]), reason)
