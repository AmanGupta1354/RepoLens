"""One format for every problem found, whether by a scanner or by a model."""

from dataclasses import asdict, dataclass

SEVERITIES = ("high", "medium", "low")
KINDS = ("bug", "security", "design")
MODEL = "Model review"  # the source name of findings that a model wrote
HOLDS, WRONG, UNSURE, NOT_CHECKED = "holds", "wrong", "unsure", "not checked"  # what the second model said


@dataclass(frozen=True)
class Source:
    by: str  # such as "Bandit B608" or "Model review"
    title: str


@dataclass(frozen=True)
class CitedLine:
    path: str
    line: int
    quote: str


@dataclass(frozen=True)
class Check:
    """What a second model said about a finding. Without a verdict, the reason says why there is none."""

    reason: str
    verdict: str = NOT_CHECKED
    evidence: tuple[CitedLine, ...] = ()
    trigger: str = ""  # an input that should show the problem, worked out by reading
    control: str = ""  # a normal input that should not
    model: str = ""


@dataclass(frozen=True)
class Finding:
    path: str
    start: int
    end: int
    quote: str  # the exact text of those lines
    kind: str
    severity: str
    title: str
    explanation: str
    sources: tuple[Source, ...]
    suggestion: str = ""
    model: str = ""  # which model wrote it, so that another one checks it
    check: Check | None = None

    @property
    def label(self) -> str:
        """Nothing is executed, so no label claims that a problem is proven."""
        if self.kind == "design":
            return "DESIGN NOTE"
        return "REJECTED" if self.check and self.check.verdict == WRONG else "LIKELY"

    @property
    def verified(self) -> bool:
        """A second model tried to disprove it and could not. Both can still be wrong."""
        return self.check is not None and self.check.verdict == HOLDS


def as_dict(number: int, finding: Finding) -> dict:
    return {"id": f"R{number}", "label": finding.label, "verified": finding.verified, **asdict(finding)}
