"""Writes a finished analysis as one Markdown file, with the same parts and warnings as the page.

It only arranges results that were already checked. No model is asked.
"""

from collections.abc import Callable
from datetime import datetime

from repolens.report.safe_text import code, code_block, escape, link, plain

MAX_FILES = 100  # a longer list belongs on the page
LANGUAGES = {"python": "python", "javascript": "jsx", "typescript": "typescript", "tsx": "tsx"}
STEPS = {  # the parts that can be missing from a partial result
    "vectors": "Search by meaning, for the chat",
    "notes": "Notes about the files",
    "summary": "Overview",
    "architecture": "Architecture",
    "scan": "Code scanners",
    "explanation": "Explanation",
    "review": "Review",
    "verify": "Second check of the findings",
}
VERDICTS = {
    "holds": "A second model could not disprove this",
    "unsure": "A second model could not decide",
    "wrong": "A second model rejected this",
}
HOW = {  # how one file uses another
    "import": lambda place: "imports it",
    "call": lambda place: f"calls {code(place['dst_symbol'])}",
    "http": lambda place: f"requests {code(place['detail'])}",
}
TOO_OLD = "RepoLens did not have this part yet when it made this analysis. Analyse the repository again to get it."
NOT_STATED = "The repository does not name this problem itself. It was concluded from what the project offers."
Linker = Callable[..., str]


def bullets(lines: list[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def numbered(lines: list[str]) -> str:
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, start=1))


def count(number: int, thing: str) -> str:
    return f"{number:,} {thing}" + ("" if number == 1 else "s")


def cited(text: str, sources: list[dict], to: Linker) -> str:
    return f"{plain(text)} ({', '.join(to(source) for source in sources)})"


def write_header(analysis: dict, repo_url: str) -> list[str]:
    sha, stages, usage = analysis["commit_sha"], analysis["stages"], analysis["usage"]
    end = datetime.fromisoformat(analysis["finished_at"])
    minutes, seconds = divmod(round((end - datetime.fromisoformat(stages[0]["started_at"])).total_seconds()), 60)
    facts = [
        f"Repository: [{code(analysis['owner'] + '/' + analysis['name'])}]({repo_url})",
        f"Commit: [{code(sha[:7])}]({repo_url}/tree/{sha})",
        f"Result: {analysis['status']}",
        f"Analysed on {end.day} {end:%B %Y} in {f'{minutes} min ' if minutes else ''}{seconds} s, "
        f"with {count(usage['calls'], 'model call')} and {count(usage['tokens'], 'token')} "
        "(answers saved from earlier analyses are not counted)",
    ]
    parts = [
        f"# RepoLens report: {escape(analysis['name'])}",
        bullets(facts),
        "AI models wrote this report from the code. Nothing was run. The links lead to the lines that each statement is "
        "based on, but a statement can still be wrong, so read the lines before you rely on it.",
    ]
    gaps = [
        f"{STEPS.get(stage['name'], stage['name'])}: {plain(stage['detail'])}"
        for stage in stages
        if stage["status"] in ("failed", "partial")
    ]
    if gaps:
        parts += ["**This result is partial.** Not finished:", bullets(gaps)]
    return parts


def write_overview(summary: dict, to: Linker) -> list[str]:
    def texts(part: str) -> list[str]:  # older results lack some parts
        return [
            (f"**{plain(item['name'])}:** " if "name" in item else "") + cited(item["text"], item["sources"], to)
            for item in summary.get(part, [])
        ]

    parts = texts("overview")
    if problem := texts("problem"):
        note = [] if summary["problem_is_stated"] else [NOT_STATED]
        parts += ["### The problem it solves", *problem, *note]
    for part, title, write in [
        ("features", "What you can do with it", bullets),
        ("flow", "How it works", numbered),
        ("ideas", "The ideas behind it", bullets),
        ("limits", "Good to know", bullets),
        ("modules", "Main parts", bullets),
        ("stack", "Built with", bullets),
    ]:
        if items := texts(part):
            parts += [f"### {title}", write(items)]
    parts += ["### Set it up", numbered(texts("setup")) or "The repository does not say how to install or run it."]
    if summary["reading_order"]:
        steps = [f"{to(step, full=True)}: {plain(step['reason'])}" for step in summary["reading_order"]]
        parts += ["### Where to start reading", numbered(steps)]
    return parts


def write_architecture(diagram: dict, to: Linker) -> list[str]:
    names = {node["id"]: plain(node["label"]) for node in diagram["nodes"]}
    lines = []
    for arrow in diagram["arrows"]:
        places = [
            f"{to({'path': place['src'], 'start': place['line'], 'end': place['line']})} {HOW[place['kind']](place)}"
            for place in arrow["evidence"]
        ]
        label = f" ({plain(arrow['label'])})" if arrow["label"] else ""
        likely = "" if arrow["exact"] else " Likely, matched by name only."
        lines.append(f"**{names[arrow['source']]}** uses **{names[arrow['target']]}**{label}: {', '.join(places)}.{likely}")
    return [
        "Every arrow is backed by an import, a call or an HTTP request in the code. A dashed arrow was matched by name only. "
        "A model chose the parts and wrote the words.",
        code_block(diagram["mermaid"].rstrip("\n"), "mermaid"),
        "### Connections",
        bullets(lines),
    ]


def write_explanation(explanation: dict, to: Linker) -> list[str]:
    parts = []
    for topic in explanation["topics"]:
        parts.append(f"### {plain(topic['name'])}")
        if in_short := topic.get("in_short"):  # older results have none
            parts.append(cited(in_short["text"], in_short["sources"], to))
        for section in topic["sections"]:
            parts.append(f"#### {plain(section['heading'])}")
            parts += [cited(one["text"], one["sources"], to) for one in section["paragraphs"]]
    if explanation["missing"]:
        parts.append(f"Not explained: {', '.join(plain(name) for name in explanation['missing'])}.")
    return parts


def write_check(finding: dict, to: Linker) -> list[str]:
    """What the second model said. It worked this out by reading, so nothing here is called a proof."""
    check = finding.get("check")  # results from before the second check have none
    if not check:
        return []
    if check["verdict"] == "not checked":
        return [f"Not checked by a second model: {plain(check['reason'])}."]
    places = ", ".join(to({"path": one["path"], "start": one["line"], "end": one["line"]}) for one in check["evidence"])
    examples = [("Should go wrong", check["trigger"]), ("Should work", check["control"])]
    return [
        *(f"**{name}:** {plain(text)}" for name, text in examples if text),
        f"**{VERDICTS[check['verdict']]}:** {plain(check['reason'])}{f' ({places})' if places else ''} "
        f"Checked by {plain(check['model'])}.",
    ]


def write_finding(finding: dict, languages: dict[str, str | None], to: Linker) -> list[str]:
    label = finding["label"] + (", not verified" if finding["label"] == "LIKELY" and not finding["verified"] else "")
    sources = ", ".join(plain(source["by"]) for source in finding["sources"])
    return [
        f"#### [{finding['severity'].upper()}] [{label}] {plain(finding['title'])}",
        f"**Location:** {to(finding, full=True)}",
        code_block(finding["quote"], LANGUAGES.get(languages.get(finding["path"]) or "", "")),
        plain(finding["explanation"]),
        *write_check(finding, to),
        *([f"**Possible fix:** {plain(finding['suggestion'])}"] if finding["suggestion"] else []),
        f"Reported by {sources}.",
    ]


def write_file_names(title: str, paths: list[str], to: Linker) -> list[str]:
    if not paths:
        return []
    more = [f"and {len(paths) - MAX_FILES} more"] if len(paths) > MAX_FILES else []
    return [f"{title} ({len(paths)}):", bullets([to({"path": path}, full=True) for path in paths[:MAX_FILES]] + more)]


def write_review(review: dict, languages: dict[str, str | None], to: Linker) -> list[str]:
    findings = review["findings"]
    likely = [one for one in findings if one["label"] == "LIKELY"]
    rejected = [one for one in findings if one["label"] == "REJECTED"]
    groups = [
        ("Likely problems", "A second model tried to disprove these and could not. Both can still be wrong.",
         [one for one in likely if one["verified"]]),
        ("Not verified", "Reported once, and not confirmed by a second model.",
         [one for one in likely if not one["verified"]]),
        ("Design notes", "These work today, but may cause trouble later.",
         [one for one in findings if one["label"] == "DESIGN NOTE"]),
    ]  # fmt: skip
    parts = [
        "These findings come from reading the code, not from running it. Each one quotes the exact lines it is about.",
        " ".join(f"{title}: {len(members)}." for title, _, members in groups) + f" Rejected: {len(rejected)}.",
    ]
    for title, note, members in groups:
        if members:
            parts += [f"### {title} ({len(members)})", note]
            parts += [part for one in members for part in write_finding(one, languages, to)]
    if rejected:
        lines = [f"{plain(one['title'])} ({to(one)}): {plain(one['check']['reason'])}" for one in rejected]
        parts += [f"### Rejected ({len(rejected)})", "A second model says that these reports are wrong.", bullets(lines)]
    words = {"done": "", "skipped": "not run: ", "failed": "failed: "}
    return [
        *parts,
        "### What was checked",
        bullets([f"{one['name']}: {words[one['status']]}{plain(one['detail'])}" for one in review["scanners"]]),
        f"The model read {count(len(review['reviewed']), 'whole file')}. Tests are not reviewed.",
        *write_file_names("Only the beginning was read", review["partly_reviewed"], to),
        *write_file_names("Not read by the model", review["not_reviewed"], to),
    ]


def write_files(files: list[dict], to: Linker) -> list[str]:
    skipped = sum(file["skip_reason"] is not None for file in files)
    noted = [file for file in files if file["note"]]
    lines = [f"{to(file, full=True)}: {plain(file['note'])}" for file in noted[:MAX_FILES]]
    parts = [f"{count(len(files) - skipped, 'file')} read, {skipped:,} skipped."]
    return [*parts, "The most important ones first:", bullets(lines)] if lines else parts


def write_report(analysis: dict) -> str:
    repo_url = f"https://github.com/{analysis['owner']}/{analysis['name']}"
    details = {stage["name"]: stage["detail"] for stage in analysis["stages"]}
    languages = {file["path"]: file["language"] for file in analysis["files"]}

    def to(source: dict, full: bool = False) -> str:
        return link(repo_url, analysis["commit_sha"], source, full)

    parts = write_header(analysis, repo_url)
    for title, name, write in [
        ("Overview", "summary", write_overview),
        ("Architecture", "architecture", write_architecture),
        ("Explanation", "explanation", write_explanation),
        ("Review", "review", lambda review, to: write_review(review, languages, to)),
    ]:
        result = analysis[name]
        parts += [f"## {title}", *(write(result, to) if result else [f"Not available. {plain(details.get(name, TOO_OLD))}"])]
    parts += ["## Files", *write_files(analysis["files"], to)]
    return "\n\n".join(parts) + "\n"
