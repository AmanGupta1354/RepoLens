"""Asks another model to disprove each finding. It gets the claim and the code, never the reviewer's explanation.

Reading the explanation would lead it to agree. Its own answer goes through the evidence gate as well:
a verdict that points at no real line does not count.
"""

import logging
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace

from pydantic import BaseModel, Field

from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.prompting import load_prompt, wrap_untrusted
from repolens.llm.router import AllModelsFailed, LlmRequest, LlmRouter
from repolens.parsing.graph import Edge
from repolens.parsing.model import FileFacts
from repolens.review.context import Shown, choose_code
from repolens.review.evidence import NoEvidence, check_quote, copy_lines
from repolens.review.finding import HOLDS, MODEL, UNSURE, WRONG, Check, CitedLine, Finding
from repolens.summary.sources import find_path

log = logging.getLogger("repolens.review")

PARALLEL_CALLS = 12  # the slow model gets the first ones, the others need not wait for it
HIDDEN = "[hidden secret]"


class ProposedLine(BaseModel):
    file: str = Field(description="The file ID you were given, such as F2")
    line: str = Field(description="One line copied as it is shown, with its number")


class Verdict(BaseModel):
    """What the model writes. The verdict comes last, so that the model works it out before it decides."""

    reason: str
    evidence: list[ProposedLine] = Field(json_schema_extra={"minItems": 1, "maxItems": 4})
    trigger: str
    control: str
    verdict: str = Field(description="wrong, holds or unsure")


@dataclass
class Verification:
    findings: list[Finding] = field(default_factory=list)
    problem: str | None = None  # why some findings were not checked


def why_not_checked(finding: Finding) -> str | None:
    if finding.kind == "design":
        return "it is a judgement, so there is nothing to disprove"
    if HIDDEN in finding.quote and any(source.by != MODEL for source in finding.sources):
        return "the value is hidden from the models, so none of them can judge it"
    return None


def write_request(finding: Finding, shown: list[Shown]) -> LlmRequest:
    prompt = load_prompt("verify")
    code = "\n\n".join(
        f"=== F{number} {part.path}, lines {part.start} to {part.end} ({part.why}) ===\n{part.text}"
        for number, part in enumerate(shown, start=1)
    )
    claim = f"{finding.title}\nIt is about F1, lines {finding.start} to {finding.end}."
    user = (
        f"The code:\n{wrap_untrusted(code)}\n\nThe claim:\n{wrap_untrusted(claim)}\n\n"
        "Now check this claim. Is it wrong, does it hold, or are you unsure?"
    )
    # The model that wrote the finding would only agree with itself.
    return LlmRequest(
        "verifier",
        prompt.version,
        prompt.text,
        user,
        schema=Verdict,
        max_output_tokens=1500,
        avoid_model=finding.model or None,
    )


def check_evidence(proposed: list[ProposedLine], shown: list[Shown], texts: dict[str, str]) -> tuple[CitedLine, ...]:
    """Keep the lines that are really in the code. The text we show is copied from the file."""
    paths = {f"F{number}": part.path for number, part in enumerate(shown, start=1)}
    kept = {}
    for item in proposed:
        path = find_path(item.file, paths)
        try:
            if path is None:
                raise NoEvidence("the model was not shown that file")
            line, _ = check_quote([item.line], texts[path])
            kept[path, line] = CitedLine(path, line, copy_lines(texts[path], line, line))
        except NoEvidence as reason:
            log.warning("Dropped a line cited by the verifier in %s: %s", ascii(item.file[:200]), reason)
    return tuple(kept.values())


def to_check(answer: Verdict, model: str, shown: list[Shown], texts: dict[str, str]) -> Check:
    evidence = check_evidence(answer.evidence, shown, texts)
    if not evidence:
        return Check(reason="the second model pointed at no real line, so its answer does not count")
    verdict = answer.verdict.strip().lower()

    def tidy(text: str) -> str:
        return " ".join(text.split())

    return Check(
        verdict=verdict if verdict in (HOLDS, WRONG) else UNSURE,
        reason=tidy(answer.reason),
        evidence=evidence,
        trigger=tidy(answer.trigger),
        control=tidy(answer.control),
        model=model,
    )


def keep_second_tries(budget: Budget, checks: list[Future]) -> None:
    """Wait until every running check can still make two calls, and the next check one.

    A model can fail after a long wait. Without this, less serious findings used up the calls in that time,
    and a serious one was left without an answer.
    """
    running = [one for one in checks if not one.done()]
    while running and budget.left < 2 * len(running) + 1:
        running = list(wait(running, return_when=FIRST_COMPLETED).not_done)


def verify_findings(
    router: LlmRouter,
    budget: Budget,
    findings: list[Finding],
    facts: dict[str, FileFacts],
    edges: list[Edge],
    texts: dict[str, str],
) -> Verification:
    """Check the findings in the given order, the most serious ones first, until the budget is used up."""
    result = Verification()

    def check(finding: Finding) -> tuple[Check, str | None]:
        skipped = why_not_checked(finding)
        if skipped:
            return Check(reason=skipped), None
        shown = choose_code(finding, facts, edges, texts)
        try:
            reply = router.ask(write_request(finding, shown), budget)
        except BudgetExhausted as error:
            return Check(reason="the limit for one analysis was reached first"), str(error)
        except AllModelsFailed as error:
            return Check(reason="no other model answered"), str(error)
        return to_check(reply.data, router.public_name(reply.model), shown, texts), None

    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        checks: list[Future] = []
        for finding in findings:
            keep_second_tries(budget, checks)
            checks.append(pool.submit(check, finding))
        for finding, (checked, problem) in zip(findings, (one.result() for one in checks)):
            result.findings.append(replace(finding, check=checked))
            result.problem = result.problem or problem
            if checked.verdict == WRONG:
                log.info("Rejected %s:%d: %s", ascii(finding.path), finding.start, ascii(checked.reason[:300]))
    return result
