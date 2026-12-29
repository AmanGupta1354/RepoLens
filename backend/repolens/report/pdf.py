"""Writes a finished analysis as a PDF, with the same parts and warnings as the page.

It only arranges results that were already checked. No model is asked. The text has no file names in its sentences: small
numbers lead to the list of sources at the end, and every source there leads to the lines on GitHub.
"""

import posixpath
from collections import Counter
from datetime import datetime
from io import BytesIO
from itertools import groupby
from threading import Lock

from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    FrameBreak,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    Paragraph,
    Spacer,
)
from reportlab.platypus.tableofcontents import TableOfContents

from repolens.report.cover import draw_cover
from repolens.report.diagram import Diagram
from repolens.report.fonts import BOLD, CODE, TEXT
from repolens.report.layout import (
    ACCENT,
    AMBER,
    BODY,
    CHAPTER,
    CORAL,
    EDGE,
    INK,
    LABEL,
    LEAD,
    MINT,
    MUTED,
    NAME,
    NUMBER,
    SEVERITY,
    SMALL,
    SOURCE,
    TEXT_WIDTH,
    TITLE,
    Beside,
    Report,
    code_block,
    style,
)
from repolens.report.safe_text import address, code, lines_of, link, one_line, plain, show

MAX_FILES = 100  # a longer list belongs on the page
STEPS = {  # the parts that can be missing from a partial result
    "vectors": "Search by meaning, for the chat",
    "notes": "Notes about the files",
    "summary": "Summary",
    "architecture": "Architecture",
    "scan": "Code scanners",
    "explanation": "Explanation",
    "review": "Review",
    "verify": "Second check of the findings",
}
VERDICTS = {
    "holds": ("A second model could not disprove this", MINT),
    "unsure": ("A second model could not decide", AMBER),
    "wrong": ("A second model rejected this", MUTED),
}
KINDS = {"bug": "Bug", "security": "Security", "design": "Design"}
TOO_OLD = "RepoLens did not have this part yet when it made this analysis. Analyse the repository again to get it."
NOT_STATED = "The repository does not name this problem itself. It was concluded from what the project offers."
ONE_AT_A_TIME = Lock()  # ReportLab keeps the letters in use inside the shared fonts


def count(number: int, thing: str) -> str:
    return f"{number:,} {thing}" + ("" if number == 1 else "s")


def color(text: str, shade) -> str:
    return f'<font color="{shade.hexval()}">{text}</font>'


class Sources:
    """Gives every place in the code a number, in the order in which the report names them."""

    def __init__(self, repo_url: str, sha: str):
        self.repo_url, self.sha = repo_url, sha
        self.numbers: dict[tuple, int] = {}

    def address(self, source: dict) -> str:
        return address(self.repo_url, self.sha, source)

    def cite(self, sources: list[dict]) -> str:
        """The small numbers behind a statement, such as 3-5, 9."""
        keys = [(one["path"], one.get("start"), one.get("end")) for one in sources]
        found = sorted({self.numbers.setdefault(key, len(self.numbers) + 1) for key in keys})
        runs = [[number for _, number in run] for _, run in groupby(enumerate(found), key=lambda pair: pair[1] - pair[0])]
        texts = [f"{run[0]}" if len(run) == 1 else f"{run[0]}–{run[-1]}" for run in runs]
        marks = ",&nbsp;".join(link(f"#source{run[0]}", color(text, ACCENT)) for run, text in zip(runs, texts, strict=True))
        return f'&nbsp;<super rise="3.2" size="6.8">{marks}</super>' if marks else ""  # never alone on a new line

    def write(self) -> list[Flowable]:
        rows = []
        for (path, start, end), number in self.numbers.items():
            source = {"path": path, "start": start, "end": end}
            where = f", {lines_of(source)}" if start else ""
            text = link(self.address(source), color(show(one_line(path)), INK) + where)
            rows.append(Paragraph(f'<a name="source{number}"/>{color(str(number), ACCENT)}&nbsp;&nbsp; {text}', SOURCE))
        return rows


# --- building blocks ---


def heading(title: str, look, level: int, key: str) -> Paragraph:
    paragraph = Paragraph(show(one_line(title), look.fontName), look)
    paragraph.entry = (level, one_line(title), key)
    return paragraph


def chapter(title: str, template: str = "text") -> list[Flowable]:
    return [NextPageTemplate(template), PageBreak(), heading(title, CHAPTER, 0, f"chapter-{title}")]


def section(title: str, key: str) -> Flowable:
    return heading(title, TITLE, 1, key)


def said(item: dict, sources: Sources, look=BODY) -> Paragraph:
    return Paragraph(plain(item["text"], look.fontSize) + sources.cite(item["sources"]), look)


def named(item: dict, sources: Sources) -> Flowable:
    return Beside(plain(item["name"], 10, BOLD), LABEL, said(item, sources))


def numbered(texts: list[str]) -> list[Flowable]:
    """Steps, with a line in the margin that leads from one number to the next."""
    look = style("step", 10, 15.5, spaceAfter=15, allowWidows=0, allowOrphans=0)
    return [Beside(str(n), NUMBER, Paragraph(text, look), line=n < len(texts)) for n, text in enumerate(texts, start=1)]


def missing(detail: str) -> list[Flowable]:
    return [Paragraph(f"Not available. {plain(detail)}", BODY)]


class Squares(Flowable):
    """One square for each finding, sorted by group and by how serious it is. A click leads to the finding."""

    def __init__(self, groups: list[tuple[str, list[dict]]]):
        super().__init__()
        self.groups = [(title, members) for title, members in groups if members]
        self.name_width, self.size, self.per_row = 118, 11, int((TEXT_WIDTH - 118) / 14)

    def wrap(self, width, height):
        self.rows = [(len(members) - 1) // self.per_row + 1 for _, members in self.groups]
        self.height = sum(14 * rows + 7 for rows in self.rows) + 18
        return width, self.height

    def draw(self):
        canvas, y = self.canv, self.height
        for (title, members), rows in zip(self.groups, self.rows, strict=True):
            canvas.setFont(TEXT, 9)
            canvas.setFillColor(INK)
            canvas.drawString(0, y - 9, f"{title} ({len(members)})")
            for index, one in enumerate(members):
                x, top = self.name_width + index % self.per_row * 14, y - index // self.per_row * 14
                shade, rejected = SEVERITY[one["severity"]], one["label"] == "REJECTED"
                canvas.setStrokeColor(EDGE if rejected else shade)
                canvas.setFillColor(shade)
                canvas.setLineWidth(0.8)
                canvas.rect(x, top - self.size, self.size, self.size, stroke=1, fill=0 if rejected else 1)
                canvas.linkRect("", f"finding-{one['id']}", (x, top - self.size, x + self.size, top), relative=1)
            y -= 14 * rows + 7
        x = self.name_width
        canvas.setFont(TEXT, 8)
        for severity, shade in SEVERITY.items():
            canvas.setFillColor(shade)
            canvas.rect(x, 1, 7, 7, stroke=0, fill=1)
            canvas.setFillColor(MUTED)
            canvas.drawString(x + 11, 1.5, severity.capitalize())
            x += 58


class Bars(Flowable):
    """How many files have which ending."""

    def __init__(self, files: list[dict]):
        super().__init__()
        endings = Counter(posixpath.splitext(file["path"])[1].lower() or "no ending" for file in files).most_common()
        self.rows = endings[:6]
        if others := sum(number for _, number in endings[6:]):
            self.rows.append(("others", others))

    def wrap(self, width, height):
        self.width, self.height = width, 17 * len(self.rows) + 12
        return width, self.height

    def draw(self):
        canvas, most = self.canv, max(number for _, number in self.rows)
        for index, (ending, number) in enumerate(self.rows):
            y, length = self.height - 17 * index - 11, (self.width - 110) * number / most
            line = Paragraph(show(one_line(ending)[:12], CODE), style("ending", 8, 10, CODE))
            line.wrap(76, 12)
            line.drawOn(canvas, 0, y - 1.5)
            canvas.setFillColor(ACCENT)
            canvas.rect(78, y, max(length, 1), 8, stroke=0, fill=1)
            canvas.setFillColor(MUTED)
            canvas.setFont(TEXT, 8)
            canvas.drawString(84 + max(length, 1), y + 1, f"{number:,}")


# --- the parts of the report ---


def write_contents(analysis: dict) -> list[Flowable]:
    contents = TableOfContents(dotsMinLevel=9)
    contents.levelStyles = [
        style("contents0", 11, 16, BOLD, spaceBefore=8),
        style("contents1", 9.5, 14, color=MUTED),
    ]
    gaps = [
        f"<b>{show(STEPS.get(stage['name'], stage['name']))}:</b> {plain(stage['detail'], 9.5)}"
        for stage in analysis["stages"]
        if stage["status"] in ("failed", "partial")
    ]
    usage, note = analysis["usage"], style("about", 9.5, 14.5, spaceAfter=6)
    partial = [
        Paragraph(color("This result is partial", AMBER), NAME),
        Paragraph("These parts are not finished:", note),
        *(Paragraph(gap, note) for gap in gaps),
        Spacer(0, 10),
    ]
    return [
        Paragraph("Contents", CHAPTER), contents, FrameBreak(), Spacer(0, 62),
        *(partial if gaps else []),
        Paragraph("How this report was made", NAME),
        Paragraph("AI models wrote these texts from the code. Nothing was run.", note),
        Paragraph(
            "The small numbers behind the statements lead to the sources at the end, and from there to the exact lines on GitHub.", note,
        ),
        Paragraph("A statement can still be wrong, so read the lines before you rely on it.", note),
        Paragraph(
            f"The analysis took {duration(analysis)}, with {count(usage['calls'], 'model call')} and "
            f"{count(usage['tokens'], 'token')}. Answers saved from earlier analyses are not counted.", note,
        ),
    ]  # fmt: skip


def write_summary(summary: dict, sources: Sources) -> list[Flowable]:
    def items(part: str) -> list[dict]:  # older results lack some parts
        return summary.get(part, [])

    def steps(part: str) -> list[Flowable]:
        return numbered([
            (f"<b>{plain(one['name'], 10, BOLD)}</b><br/>" if "name" in one else "") + plain(one["text"]) + sources.cite(one["sources"])
            for one in items(part)
        ])  # fmt: skip

    parts = [section("What it does", "what")]
    parts += [said(one, sources, LEAD if index == 0 else BODY) for index, one in enumerate(items("overview"))]
    if items("problem"):
        parts += [section("The problem it solves", "problem"), *(said(one, sources) for one in items("problem"))]
        if not summary["problem_is_stated"]:
            parts.append(Paragraph(NOT_STATED, SMALL))
    if items("features"):
        parts += [section("What you can do with it", "features"), *(named(one, sources) for one in items("features"))]
    if items("flow"):
        parts += [section("How it works", "flow"), *steps("flow")]
    if items("ideas"):
        parts += [section("The ideas behind it", "ideas"), *(named(one, sources) for one in items("ideas"))]
    if items("limits"):
        parts += [section("Good to know", "limits"), *(said(one, sources) for one in items("limits"))]
    if items("modules"):
        parts += [section("Main parts", "modules"), *(named(one, sources) for one in items("modules"))]
    if items("stack"):
        tight = style("stack", 10, 14.5, spaceAfter=3.5)
        parts += [section("Built with", "stack"), *(said(one, sources, tight) for one in items("stack"))]
    parts.append(section("Set it up", "setup"))
    parts += steps("setup") or [Paragraph("The repository does not say how to install or run it.", BODY)]
    if summary["reading_order"]:
        parts += [section("Where to start reading", "reading")]
        parts += numbered([
            f"{link(sources.address({'path': one['path']}), code(one['path'], 10))}<br/>{plain(one['reason'])}"
            for one in summary["reading_order"]
        ])  # fmt: skip
    return parts


def write_diagram(picture: Diagram) -> list[Flowable]:
    legend = "An arrow leads from a part to a part that it uses. A dashed arrow was matched by name only, so it is likely but not certain. "
    if picture.findings:
        legend += f"{color('A red frame', CORAL)} marks a part with findings, with their number. "
    return [
        Paragraph(legend + "Select a box to read its file on GitHub.", SMALL),
        Spacer(0, 8),
        picture,
    ]


def write_connections(diagram: dict, sources: Sources) -> list[Flowable]:
    names = {node["id"]: node["label"] for node in diagram["nodes"]}
    paths = {node["id"]: node["path"] for node in diagram["nodes"]}
    parts = [
        section("Connections", "connections"),
        Paragraph(
            "Every arrow is backed by an import, a call or a request in the code. An AI model chose the parts and wrote the words.",
            SMALL,
        ),
    ]
    tight = style("connection", 10, 15, spaceAfter=2)
    for source, arrows in groupby(sorted(diagram["arrows"], key=lambda one: list(names).index(one["source"])), key=lambda one: one["source"]):
        rows = [Paragraph(link(sources.address({"path": paths[source]}), code(paths[source], 9)), style("file", 9, 15, color=MUTED))]
        for arrow in arrows:
            places = [{"path": one["src"], "start": one["line"], "end": one["line"]} for one in arrow["evidence"]]
            label = f": {plain(arrow['label'])}" if arrow["label"] else ""
            likely = "" if arrow["exact"] else color(". Likely, matched by name only", MUTED)
            uses = f"{color('→', EDGE)}&nbsp; <b>{plain(names[arrow['target']], 10, BOLD)}</b>"
            rows.append(Paragraph(uses + label + likely + sources.cite(places), tight))
        parts += [KeepTogether([Beside(plain(names[source], 10, BOLD), LABEL, rows[0]), rows[1]]), *rows[2:], Spacer(0, 9)]
    return parts


def write_explanation(explanation: dict, sources: Sources) -> list[Flowable]:
    parts = []
    for number, topic in enumerate(explanation["topics"]):
        parts += [CondPageBreak(170), section(topic["name"], f"topic{number}")]
        if in_short := topic.get("in_short"):  # older results have none
            parts.append(said(in_short, sources, LEAD))
        for part in topic["sections"]:
            parts.append(Paragraph(plain(part["heading"], 10.5, BOLD), NAME))
            parts += [said(one, sources) for one in part["paragraphs"]]
    if explanation["missing"]:
        parts.append(Paragraph(f"Not explained: {', '.join(plain(name, 8.5) for name in explanation['missing'])}.", SMALL))
    return parts


def write_check(finding: dict, sources: Sources) -> list[Flowable]:
    """What the second model said. It worked this out by reading, so nothing here is called a proof."""
    check = finding.get("check")  # results from before the second check have none
    if not check:
        return []
    if check["verdict"] == "not checked":
        return [Paragraph(f"Not checked by a second model: {plain(check['reason'], 8.5)}.", SMALL)]
    title, shade = VERDICTS[check["verdict"]]
    places = [{"path": one["path"], "start": one["line"], "end": one["line"]} for one in check["evidence"]]
    examples = [("Should go wrong", check["trigger"]), ("Should work", check["control"])]
    tight = style("example", 10, 15, spaceAfter=4)
    return [
        Paragraph(f"<b>{color(title, shade)}</b><br/>{plain(check['reason'])}{sources.cite(places)}", BODY),
        *(Paragraph(f"<b>{name}:</b> {plain(text)}", tight) for name, text in examples if text),
    ]


def location(finding: dict, sources: Sources) -> str:
    where = lines_of(finding)
    return link(sources.address(finding), code(finding["path"], 9) + (f", {where}" if where else ""))


def write_finding(finding: dict, sources: Sources) -> list[Flowable]:
    mark = f"<b>{color(finding['severity'].capitalize(), SEVERITY[finding['severity']])}</b><br/>{KINDS[finding['kind']]}<br/>Not tested"
    title = (
        f'<a name="finding-{finding["id"]}"/><font name="{BOLD}" size="12">{plain(finding["title"], 12, BOLD)}</font><br/>'
        f'<font size="9">{color(location(finding, sources), MUTED)}</font>'
    )
    by = "Reported by " + ", ".join(plain(source["by"], 8.5) for source in finding["sources"])
    if finding.get("check") and finding["check"]["model"]:
        by += f", checked by {plain(finding['check']['model'], 8.5)}"
    return [
        CondPageBreak(130),
        Beside(mark, style("mark", 9, 14, color=MUTED), Paragraph(title, style("finding", 12, 17, spaceAfter=5))),
        Paragraph(plain(finding["explanation"]), BODY),
        code_block(finding["quote"], finding["start"]),
        *([Paragraph(f"<b>Suggested change</b><br/>{plain(finding['suggestion'])}", BODY)] if finding["suggestion"] else []),
        *write_check(finding, sources),
        Paragraph(f"{by}.", style("reported", 8.5, 12.5, color=MUTED, spaceAfter=24)),
    ]


def write_file_names(title: str, paths: list[str], sources: Sources) -> list[Flowable]:
    if not paths:
        return []
    names = ", ".join(link(sources.address({"path": path}), code(path, 8.5)) for path in paths[:MAX_FILES])
    more = f" and {len(paths) - MAX_FILES} more" if len(paths) > MAX_FILES else ""
    return [Paragraph(f"<b>{title} ({len(paths)}):</b> {names}{more}", SMALL)]


def write_review(review: dict, sources: Sources) -> list[Flowable]:
    findings = sorted(review["findings"], key=lambda one: list(SEVERITY).index(one["severity"]))
    likely = [one for one in findings if one["label"] == "LIKELY"]
    rejected = [one for one in findings if one["label"] == "REJECTED"]
    groups = [
        ("Likely problems", "A second model tried to disprove these and could not. Both can still be wrong.",
         [one for one in likely if one["verified"]]),
        ("Not verified", "Reported once, and not supported by a second model.",
         [one for one in likely if not one["verified"]]),
        ("Design notes", "These work today, but may cause trouble later.",
         [one for one in findings if one["label"] == "DESIGN NOTE"]),
    ]  # fmt: skip
    parts = [Paragraph(
        "These findings come from reading the code, not from running it. Each one quotes the exact lines it is about.", LEAD,
    )]  # fmt: skip
    if findings:
        parts += [Spacer(0, 6), Squares([*((title, members) for title, _, members in groups), ("Rejected", rejected)])]
    else:
        parts.append(Paragraph("No problems were reported. That does not prove that there are none.", BODY))
    for title, note, members in groups:
        if members:
            parts += [CondPageBreak(230), section(f"{title} ({len(members)})", title), Paragraph(note, style("note", 8.5, 12.5, color=MUTED, spaceAfter=14))]
            parts += [part for one in members for part in write_finding(one, sources)]
    if rejected:
        parts += [section(f"Rejected ({len(rejected)})", "Rejected"), Paragraph("A second model says that these reports are wrong.", SMALL)]
        for one in rejected:
            title = f'<a name="finding-{one["id"]}"/><b>{plain(one["title"], 10, BOLD)}</b><br/>'
            parts.append(Paragraph(f"{title}{color(location(one, sources), MUTED)}<br/>{plain(one['check']['reason'])}", BODY))
    words = {"done": "", "skipped": "Not run: ", "failed": "Failed: "}
    return [
        *parts,
        section("What was checked", "checked"),
        *(Beside(show(one["name"]), LABEL, Paragraph(words[one["status"]] + plain(one["detail"]), BODY)) for one in review["scanners"]),
        Paragraph(f"The model read {count(len(review['reviewed']), 'whole file')}. Tests are not reviewed.", BODY),
        *write_file_names("Only the beginning was read", review["partly_reviewed"], sources),
        *write_file_names("Not read by the model", review["not_reviewed"], sources),
    ]


def write_files(files: list[dict], sources: Sources) -> list[Flowable]:
    read = [file for file in files if file["skip_reason"] is None]
    parts = [Paragraph(f"{count(len(read), 'file')} read, {len(files) - len(read):,} skipped.", LEAD)]
    if read:
        parts += [Bars(read)]
    noted = [file for file in files if file["note"]][:MAX_FILES]
    if noted:
        parts += [section("What the most important files do", "files")]
    tight = style("file-note", 9, 13, spaceAfter=6, allowWidows=0, allowOrphans=0)
    for file in noted:
        name = link(sources.address({"path": file["path"]}), code(file["path"], 8.5))
        parts.append(Paragraph(f"{color(name, ACCENT)}<br/>{plain(file['note'], 9)}", tight))
    return parts


def duration(analysis: dict) -> str:
    end = datetime.fromisoformat(analysis["finished_at"])
    minutes, seconds = divmod(round((end - datetime.fromisoformat(analysis["stages"][0]["started_at"])).total_seconds()), 60)
    return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"


def write_story(analysis: dict, sources: Sources) -> list[Flowable]:
    details = {stage["name"]: stage["detail"] for stage in analysis["stages"]}
    story = [NextPageTemplate("columns"), PageBreak(), *write_contents(analysis)]

    def add(title: str, name: str, write) -> None:
        result = analysis[name]
        story.extend([*chapter(title), *(write(result) if result else missing(details.get(name, TOO_OLD)))])

    add("Summary", "summary", lambda summary: write_summary(summary, sources))
    if diagram := analysis["architecture"]:
        open_findings = [one for one in (analysis["review"] or {"findings": []})["findings"] if one["label"] != "REJECTED"]
        picture = Diagram(diagram, Counter(one["path"] for one in open_findings), sources.address)
        story += [*chapter("Architecture", "lying" if picture.is_wide else "full"), *write_diagram(picture)]
        story += [NextPageTemplate("text"), PageBreak(), *write_connections(diagram, sources)]
    else:
        add("Architecture", "architecture", None)
    add("Explanation", "explanation", lambda explanation: write_explanation(explanation, sources))
    add("Review", "review", lambda review: write_review(review, sources))
    story += [*chapter("Files", "columns"), *write_files(analysis["files"], sources)]
    if sources.numbers:
        story += [*chapter("Sources", "columns"), *sources.write()]
    return story


def write_pdf(analysis: dict) -> bytes:
    name, sha = f"{analysis['owner']}/{analysis['name']}", analysis["commit_sha"]
    end = datetime.fromisoformat(analysis["finished_at"])
    read = sum(file["skip_reason"] is None for file in analysis["files"])
    facts = [
        ("Analysed on", f"{end.day} {end:%B %Y}"),
        ("Commit", sha[:7]),
        ("Files read", f"{read:,}"),
        ("Result", analysis["status"].capitalize()),
    ]
    target = BytesIO()
    with ONE_AT_A_TIME:
        report = Report(target, f"RepoLens report: {name}", f"{name} at commit {sha[:7]}", lambda canvas: draw_cover(canvas, analysis, facts))
        report.multiBuild(write_story(analysis, Sources(f"https://github.com/{name}", sha)))
    return target.getvalue()
