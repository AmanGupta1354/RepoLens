"""Turns judged results into numbers and writes eval/RESULTS.md. Uses no model and no network."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from keys import Answer, Bug, Judged, Key, Question, Result

NEAR_LINES = 3
PRECISION_GOAL, RECALL_GOAL, CHAT_GOAL = 0.80, 0.60, 0.85


class NotJudged(Exception):
    """Somebody has to read the findings first. A guess would be a made-up score."""


def is_near(finding: Judged, bug: Bug) -> bool:
    """Same file, and the lines overlap or are at most 3 apart."""
    return any(
        finding.path == place.path and finding.start - NEAR_LINES <= place.line <= finding.end + NEAR_LINES
        for place in bug.places
    )


def check_judgements(key: Key, result: Result) -> None:
    bugs = {bug.id: bug for bug in key.bugs}
    open_ones = [f"{key.name} {f.id}" for f in result.findings if not (f.judgement and f.why)]
    if open_ones:
        raise NotJudged(f"Not judged yet: {', '.join(open_ones)}")
    for finding in result.findings:
        if finding.judgement in bugs:
            if not is_near(finding, bugs[finding.judgement]):
                raise ValueError(f"{key.name} {finding.id} is judged as {finding.judgement}, but it is somewhere else")
        elif finding.judgement not in ("real", "wrong"):
            raise ValueError(f"{key.name} {finding.id} has the unknown judgement '{finding.judgement}'")


@dataclass
class Score:
    reported: int = 0
    right: int = 0  # planted bugs and other real problems
    found: set[str] = field(default_factory=set)  # planted bugs, each counted once

    def __add__(self, other: "Score") -> "Score":
        return Score(self.reported + other.reported, self.right + other.right, self.found | other.found)


def score(findings: Iterable[Judged]) -> Score:
    result = Score()
    for finding in findings:
        result.reported += 1
        result.right += finding.judgement != "wrong"
        if finding.judgement not in ("real", "wrong"):
            result.found.add(finding.judgement)
    return result


def compare(result: Result) -> dict[str, Score]:
    """Score the same findings before and after the second model, so only its verdicts make the difference."""
    problems = [finding for finding in result.findings if finding.label != "DESIGN NOTE"]
    return {
        "before": score(problems),
        "after": score(finding for finding in problems if finding.label == "LIKELY"),
        "agreed": score(finding for finding in problems if finding.label == "LIKELY" and finding.verified),
    }


def is_right(question: Question, answer: Answer) -> bool:
    if not question.files:
        return not answer.answered
    return answer.answered and bool(set(question.files) & set(answer.cited))


def share(part: int, whole: int) -> str:
    """Counts beside percentages, because the numbers are small."""
    return f"{part} of {whole} ({part / whole:.0%})" if whole else "none"


def goal(part: int, whole: int, wanted: float) -> str:
    if not whole:
        return "not measured"
    return f"{share(part, whole)}, {'reached' if part / whole >= wanted else 'missed'}"


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(row) + " |" for row in [head, ["---"] * len(head), *rows])


def duration(seconds: float) -> str:
    return f"{int(seconds // 60)} min {int(seconds % 60):02d} s"


def write_results(keys: dict[str, Key], results: dict[str, Result]) -> str:
    """The page never says what a bug is. That stays in eval/expected/."""
    for name, result in results.items():
        check_judgements(keys[name], result)
    scores = {name: compare(result) for name, result in results.items()}
    fixtures = [name for name in results if not keys[name].commit]
    others = [name for name in results if keys[name].commit]
    planted = sum(len(keys[name].bugs) for name in fixtures)
    total = {step: sum((scores[name][step] for name in fixtures), Score()) for step in ("before", "after", "agreed")}

    asked = [
        (question, answer)
        for name, result in results.items()
        for question, answer in zip(keys[name].questions, result.answers, strict=True)
    ]
    with_answer = [is_right(question, answer) for question, answer in asked if question.files]
    without_answer = [is_right(question, answer) for question, answer in asked if not question.files]

    unfinished = [f"- {name}: not measured" for name in keys if name not in results]
    unfinished += [f"- {name}: {problem}" for name, result in results.items() for problem in result.problems]

    def step_row(title: str, one: Score, bugs: int) -> list[str]:
        return [title, str(one.reported), share(one.right, one.reported), share(len(one.found), bugs)]

    def goal_row(title: str, one: Score, bugs: int) -> list[str]:
        return [title, goal(one.right, one.reported, PRECISION_GOAL), goal(len(one.found), bugs, RECALL_GOAL)]

    def comparison(steps: dict[str, Score], bugs: int) -> str:
        head = ["", "Reported", "Right (precision)", "Known bugs found (recall)"]
        return table(
            head,
            [
                step_row("Reviewer and scanners alone", steps["before"], bugs),
                step_row("After the second model", steps["after"], bugs),
                step_row("Only those the second model agreed with", steps["agreed"], bugs),
            ],
        )

    parts = [
        "# Evaluation results",
        "Written by `python eval/run_eval.py --score` from the saved results in `eval/expected/results/`. Do not edit.",
        "## Goals",
        table(
            ["", f"Findings that are right (goal: {PRECISION_GOAL:.0%})", f"Known bugs found (goal: {RECALL_GOAL:.0%})"],
            [goal_row("Test repositories", total["after"], planted)]
            + [goal_row(name, scores[name]["after"], len(keys[name].bugs)) for name in others],
        ),
        f"Chat answers that cite the right file (goal: {CHAT_GOAL:.0%}): {goal(sum(with_answer), len(with_answer), CHAT_GOAL)}",
        "## Time and cost",
        table(
            ["Repository", "Code", "Result", "Time", "Model calls", "Tokens"],
            [
                [name, f"{r.code_files} files, {r.code_lines:,} lines", r.status, duration(r.seconds), str(r.calls), f"{r.tokens:,}"]
                for name, r in results.items()
            ],
        ),  # fmt: skip
        "## Findings",
        table(
            ["Repository", "Known bugs", "Found", "Missed", "Other real problems", "False alarms", "Design notes"],
            [findings_row(keys[name], result) for name, result in results.items()],
        ),
        "## What the second model adds",
        "The same findings, scored before and after the second model checked them.",
        f"### Test repositories, {planted} planted bugs",
        comparison(total, planted),
    ]
    for name in others:
        parts += [f"### {name}, {len(keys[name].bugs)} known bugs", comparison(scores[name], len(keys[name].bugs))]
    parts += [
        "## Chat",
        table(
            ["", "Right"],
            [
                ["Questions that the code answers", share(sum(with_answer), len(with_answer))],
                ["Questions that the code does not answer, and the chat says so", share(sum(without_answer), len(without_answer))],
            ],
        ),  # fmt: skip
        "## Which models answered",
        table(
            ["Repository", "Reviewer", "Second model", "Chat"],
            [[name, *(models_of(result, role) for role in ("reviewer", "verifier", "chat"))] for name, result in results.items()],
        ),  # fmt: skip
        "## What did not finish",
        "\n".join(unfinished) or "Everything finished.",
        LIMITS,
    ]
    return "\n\n".join(parts) + "\n"


def findings_row(key: Key, result: Result) -> list[str]:
    likely = [finding for finding in result.findings if finding.label == "LIKELY"]
    found = compare(result)["after"].found
    missed = [bug.id for bug in key.bugs if bug.id not in found]
    return [
        key.name, str(len(key.bugs)), ", ".join(sorted(found)) or "-", ", ".join(missed) or "-",
        str(sum(finding.judgement == "real" for finding in likely)),
        str(sum(finding.judgement == "wrong" for finding in likely)),
        str(sum(finding.label == "DESIGN NOTE" for finding in result.findings)),
    ]  # fmt: skip


def models_of(result: Result, role: str) -> str:
    return ", ".join(f"{model} ({count})" for model, count in result.models.get(role, {}).items()) or "-"


LIMITS = """## How to read this

- This page shows one run of each repository. The models do not answer the same way every time, so another run gives other numbers.
- The numbers are small. With 15 planted bugs, one bug more or less changes recall by 7 points.
- The test repositories are small and were written for this test, by the same people who built RepoLens. Bugs in real
  projects can be harder to see.
- A finding counts as right if whoever read the code agrees with it, even if the bug was not planted. Two findings about the same
  bug count as two right findings, but as one bug found. Every judgement and its reason are in `eval/expected/results/`. Some are
  close calls, and nobody else has checked them.
- The time depends on how busy the free services are. The first repository of a run also waits for models that do not answer; the
  router then leaves them out for ten minutes.
- "Not finished" is part of the result: past 40 model calls, RepoLens stops and says what is missing."""
