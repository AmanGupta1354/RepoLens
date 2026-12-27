"""Finds keys and passwords, and hides them before anything is stored or sent to a model.

This runs right after the download. Everything later (search, models, the code pane) reads the
hidden version, so no other stage has to remember to hide anything.
"""

import json
from dataclasses import dataclass, field

from repolens.llm.prompting import SECRETS, hidden, mask_secrets
from repolens.parsing.graph import is_test
from repolens.review.finding import Finding, Source
from repolens.review.scanners import ScannerReport, count, quote_lines
from repolens.review.workspace import ScannerFailed, find_tool, plain_copies, run_tool

EXPLANATION = (
    "This line looks like it contains a key or password, so RepoLens hid the value. If it is real, everyone can read it "
    "in the public repository."
)
SUGGESTION = "Replace the key with a new one. Deleting the line is not enough, because the Git history keeps it."


@dataclass(frozen=True)
class Leak:
    path: str
    start: int
    end: int
    rule: str
    secret: str = field(repr=False)  # so that it cannot end up in a log by accident


def run_gitleaks(texts: dict[str, str]) -> tuple[list[Leak], ScannerReport]:
    tool = find_tool("gitleaks")
    if tool is None:
        return [], ScannerReport(
            "Gitleaks", "skipped", "it is not installed, so only well-known key formats are hidden"
        )
    try:
        with plain_copies(texts) as (folder, paths):
            report = folder.parent / "report.json"
            options = ["--no-banner", "--log-level", "error", "--exit-code", "0", "--ignore-gitleaks-allow"]
            run_tool([tool, "dir", ".", *options, "--report-format", "json", "--report-path", str(report)], folder)
            leaks = json.loads(report.read_text(encoding="utf-8")) or []
            names = [(str(leak["File"]).replace("\\", "/").rpartition("/")[2], leak) for leak in leaks]
            found = [
                Leak(
                    paths[name], int(leak["StartLine"]), int(leak["EndLine"]), str(leak["RuleID"]), str(leak["Secret"])
                )
                for name, leak in names
                if name in paths
            ]
    except (ScannerFailed, OSError, ValueError, KeyError, TypeError) as error:
        reason = str(error) if isinstance(error, ScannerFailed) else "its output could not be read"
        return [], ScannerReport("Gitleaks", "failed", f"{reason}. Only well-known key formats are hidden")
    return found, ScannerReport("Gitleaks", "done", f"{count(len(found), 'report')} from {count(len(texts), 'file')}")


def find_line(text: str, leak: Leak) -> int:
    """Some rules report a whole block, such as a Kubernetes secret. Point at the line with the value in it."""
    first = leak.secret.split("\n")[0]
    numbered = enumerate(text.split("\n")[leak.start - 1 : leak.end], start=leak.start)
    return next((number for number, line in numbered if first and first in line), leak.start)


def hide_leak(text: str, leak: Leak) -> str:
    """Hide the value on its own lines, and everywhere else in the file if it is too long to be there by chance."""
    lines = text.split("\n")
    place = "\n".join(lines[leak.start - 1 : leak.end])
    if leak.secret.strip() and leak.secret in place:
        place = place.replace(leak.secret, hidden(leak.secret))
    else:  # Gitleaks also reports values that it decoded first. Then hide the whole lines.
        place = hidden(place)
    text = "\n".join([*lines[: leak.start - 1], place, *lines[leak.end :]])
    return text.replace(leak.secret, hidden(leak.secret)) if len(leak.secret) >= 8 else text


def hide_secrets(texts: dict[str, str]) -> tuple[dict[str, str], list[Finding], ScannerReport]:
    """Return the texts without secrets, a finding for each line that had one, and how Gitleaks did."""
    leaks, report = run_gitleaks(texts)
    places = {(leak.path, find_line(texts[leak.path], leak)): f"Gitleaks {leak.rule}" for leak in leaks}
    safe = dict(texts)
    for path, text in texts.items():
        for match in SECRETS.finditer(text):
            places.setdefault((path, text.count("\n", 0, match.start()) + 1), "Key format check")
    # Two rules can report the same value. A long value may contain a short one, so the long ones go first.
    different = {(leak.path, find_line(texts[leak.path], leak), leak.secret): leak for leak in leaks}.values()
    for leak in sorted(different, key=lambda leak: len(leak.secret), reverse=True):
        safe[leak.path] = hide_leak(safe[leak.path], leak)
    safe = {path: mask_secrets(text) for path, text in safe.items()}
    findings = []
    for (path, line), source in sorted(places.items()):
        severity = "low" if is_test(path) else "high"  # keys in tests are usually made up
        _, quote = quote_lines(safe[path], line, line)
        title = "Possible secret in the code"
        findings.append(
            Finding(
                path, line, line, quote, "security", severity, title, EXPLANATION, (Source(source, title),), SUGGESTION
            )
        )
    return safe, findings, report
