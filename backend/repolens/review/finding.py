"""One format for every problem found, whether by a scanner or by a model."""

from dataclasses import asdict, dataclass

SEVERITIES = ("high", "medium", "low")
KINDS = ("bug", "security", "design")
MODEL = "Model review"  # the source name of findings that a model wrote


@dataclass(frozen=True)
class Source:
    by: str  # such as "Bandit B608" or "Model review"
    title: str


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
    model: str = ""  # which model wrote it, so that another one can check it later

    @property
    def label(self) -> str:
        """Nothing is executed, so no label claims that a problem is proven."""
        return "DESIGN NOTE" if self.kind == "design" else "LIKELY"


def as_dict(number: int, finding: Finding) -> dict:
    return {"id": f"R{number}", "label": finding.label, "verified": False, **asdict(finding)}
