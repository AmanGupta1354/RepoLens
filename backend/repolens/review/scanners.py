"""Runs Ruff, Bandit and Semgrep on copies of the files. They only read the code, they never run it.

Each scanner is told to ignore comments that switch it off, because the repository wrote those.
"""

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from repolens.ingest.file_filter import language_of
from repolens.review.evidence import copy_lines
from repolens.review.finding import Finding, Source
from repolens.review.workspace import ScannerFailed, find_tool, plain_copies, run_tool
from repolens.summary.sources import count_lines

RULES = Path(__file__).with_name("rules.yaml")
MAX_QUOTE_LINES = 8

# Only rules that point at likely mistakes. Style rules would bury them.
RUFF_RULES = [
    "F601", "F621", "F622", "F632", "F701", "F702", "F704", "F706", "F707", "F811", "F821", "F822", "F823", "PLE",
    "B002", "B003", "B005", "B006", "B012", "B015", "B016", "B018", "B020", "B021", "B023", "B025", "B029", "B030",
    "B031", "B032", "B035", "B909", "ASYNC210", "ASYNC220", "ASYNC221", "ASYNC222", "ASYNC251",
]  # fmt: skip


@dataclass(frozen=True)
class Hit:
    """What a scanner reported, before we turn it into a finding."""

    file: str  # the made-up name
    start: int
    end: int
    rule: str
    message: str
    severity: str
    kind: str = "security"


@dataclass(frozen=True)
class ScannerReport:
    name: str
    status: str  # done, skipped or failed
    detail: str


def count(number: int, thing: str) -> str:
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def ruff(tool: str, folder: Path) -> list[Hit]:
    ignore = ["--isolated", "--ignore-noqa", "--no-respect-gitignore"]
    options = ["--no-cache", "--exit-zero", "--quiet", "--output-format", "json"]
    output = run_tool([tool, "check", *ignore, *options, "--select", ",".join(RUFF_RULES), "."], folder)
    return [
        Hit(
            Path(r["filename"]).name,
            r["location"]["row"],
            r["end_location"]["row"],
            r["code"],
            r["message"],
            "medium",
            "bug",
        )
        for r in json.loads(output)
        if r["code"] in RUFF_RULES or str(r["code"]).startswith("PLE")  # a file it cannot parse has no code
    ]


def bandit(tool: str, folder: Path) -> list[Hit]:
    options = ["--recursive", "--quiet", "--ignore-nosec", "--exit-zero", "--format", "json"]
    levels = ["--severity-level", "medium", "--confidence-level", "medium"]
    output = run_tool([tool, *options, *levels, "."], folder)
    return [
        Hit(
            Path(r["filename"]).name, r["line_number"], max(r["line_range"]), r["test_id"], r["issue_text"],
            r["issue_severity"].lower(),
        )
        for r in json.loads(output)["results"]
    ]  # fmt: skip


def semgrep(tool: str, folder: Path) -> list[Hit]:
    options = [
        "--json",
        "--metrics=off",
        "--disable-version-check",
        "--disable-nosem",
        "--jobs",
        "2",
        "--timeout",
        "10",
    ]
    # Without a project root it searches the parent folders for one, which can take very long.
    place = ["--no-git-ignore", "--project-root", "."]
    # Its own settings file could hold the user's login, so point it at an empty place.
    output = run_tool(
        [tool, "scan", "--config", str(RULES), *options, *place, "."],
        folder,
        SEMGREP_SETTINGS_FILE=str(folder.parent / "semgrep-settings.yml"),
        SEMGREP_LOG_FILE=str(folder.parent / "semgrep.log"),
    )
    return [
        Hit(
            Path(r["path"]).name, r["start"]["line"], r["end"]["line"], r["check_id"].rpartition(".")[2],
            r["extra"]["message"], "high" if r["extra"]["severity"] == "ERROR" else "medium",
        )
        for r in json.loads(output)["results"]
    ]  # fmt: skip


SCANNERS: dict[str, tuple[Callable[[str, Path], list[Hit]], bool]] = {  # name -> (function, reads only Python)
    "Ruff": (ruff, True),
    "Bandit": (bandit, True),
    "Semgrep": (semgrep, False),
}


def quote_lines(text: str, start: int, end: int) -> tuple[int, str]:
    """Copy the lines a scanner points at. Return the last line too, because long ranges are cut."""
    end = min(end, start + MAX_QUOTE_LINES - 1, count_lines(text))
    return end, copy_lines(text, start, end)


def to_finding(name: str, hit: Hit, path: str, text: str) -> Finding:
    end, quote = quote_lines(text, hit.start, max(hit.start, hit.end))
    message = " ".join(hit.message.split())
    title = message.split(". ")[0].rstrip(".")[:120]
    return Finding(
        path, hit.start, end, quote, hit.kind, hit.severity, title, message, (Source(f"{name} {hit.rule}", title),)
    )


def run_scanner(name: str, texts: dict[str, str]) -> tuple[list[Finding], ScannerReport]:
    scan, python_only = SCANNERS[name]
    texts = {p: t for p, t in texts.items() if language_of(p) == "python" or (not python_only and language_of(p))}
    if not texts:
        return [], ScannerReport(name, "skipped", "there are no files it can read")
    tool = find_tool(name.lower())
    if tool is None:
        return [], ScannerReport(name, "skipped", "it is not installed")
    try:
        with plain_copies(texts) as (folder, paths):
            hits = [hit for hit in scan(tool, folder) if hit.file in paths]
        findings = [to_finding(name, hit, paths[hit.file], texts[paths[hit.file]]) for hit in hits]
    except (ScannerFailed, ValueError, KeyError, TypeError) as error:  # it failed, or printed something unexpected
        reason = str(error) if isinstance(error, ScannerFailed) else "its output could not be read"
        return [], ScannerReport(name, "failed", reason)
    return findings, ScannerReport(name, "done", f"{count(len(findings), 'report')} from {count(len(texts), 'file')}")


def run_scanners(texts: dict[str, str]) -> tuple[list[Finding], list[ScannerReport]]:
    with ThreadPoolExecutor(len(SCANNERS)) as pool:
        results = list(pool.map(lambda name: run_scanner(name, texts), SCANNERS))
    return [finding for findings, _ in results for finding in findings], [report for _, report in results]
