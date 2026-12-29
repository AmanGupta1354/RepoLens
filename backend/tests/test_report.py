"""The PDF report. A real PDF reader opens it, to see which text and which links a person would get."""

import copy
from io import BytesIO

import pytest
from pypdf import PdfReader
from reportlab.platypus import Paragraph

from repolens.report import diagram as drawing
from repolens.report.layout import BODY, code_block
from repolens.report.pdf import Sources, write_pdf
from repolens.report.safe_text import address, plain

REPO = "https://github.com/someone/project"
SHA = "a" * 40
HOSTILE = [
    "<script>alert(1)</script>",
    "<img src=x onerror=alert(1)>",
    "[click](https://evil.example/a)",
    "![pixel](https://evil.example/p.png)",
    "<https://evil.example/b>",
    "https://evil.example/c",
    "see www.evil.example, now",
    "ask @someone or mail me@evil.example.",
    "[a]: https://evil.example/d",
    "# Not a heading",
    "- not a list",
    "12. not a list",
    "> not a quote",
    "---",
    "***",
    "***bold*** __bold__ ~~gone~~ $x$ &lt;b&gt; a \\ b",
    "`open <b>",
    "`a```<img src=x>`",
    "``` <b>",
    "~~~ <b>",
    "`` ` <img src=x> ``",
    "one\n\n# two\n\n<b>three</b>\n===",
    "| a | b |\n|---|---|\n| <b> | c |",
    "\u202ereversed\x00",
    '<a href="https://evil.example/e">x</a><font size="90">y</font>',
    "&lt;a href='https://evil.example/f'&gt; &#60;b&#62;",
    '</a></font></super><a name="chapter-Review"/>',
]


def place(path="app/main.py", start=1, end=2):
    return {"path": path, "start": start, "end": end}


def finding(label="LIKELY", verified=True, text="It breaks.", **changes):
    check = {
        "reason": text, "verdict": {"REJECTED": "wrong", "DESIGN NOTE": "not checked"}.get(label, "holds" if verified else "unsure"),
        "evidence": [{"path": "app/main.py", "line": 2, "quote": "b"}], "trigger": text, "control": text, "model": "some-model",
    }  # fmt: skip
    return {
        "id": "R1", "label": label, "verified": verified, **place(), "quote": "a = 1\nb = 2", "kind": "bug", "severity": "high",
        "title": text, "explanation": text, "sources": [{"by": "Model review", "title": text}], "suggestion": text,
        "model": "kimi", "check": check,
    } | changes  # fmt: skip


def analysis(text="Some text.", path="app/main.py", **changes):
    """A finished analysis in which a model wrote the same text everywhere."""
    said = {"text": text, "sources": [place(path)]}
    edge = {"src": path, "dst": path, "kind": "call", "exact": False, "line": 2, "src_symbol": text, "dst_symbol": text, "detail": text}
    steps = ("download", "vectors", "notes", "summary", "architecture", "scan", "explanation", "review", "verify")
    return {
        "owner": "someone", "name": "project", "commit_sha": SHA, "status": "complete", "error": None,
        "created_at": "2026-12-27T08:00:00.000+00:00", "finished_at": "2026-12-27T08:02:05.200+00:00",
        "stages": [
            {"name": name, "status": "done", "detail": text, "started_at": "2026-12-27T08:01:00.000+00:00", "finished_at": None}
            for name in steps
        ],
        "usage": {"calls": 12, "tokens": 34567},
        "files": [
            {"path": path, "size": 900, "language": "python", "skip_reason": None, "note": text},
            {"path": "logo.png", "size": 5000, "language": None, "skip_reason": "binary or image", "note": None},
        ],
        "summary": {
            "overview": [said], "problem": [said], "problem_is_stated": False, "limits": [said], "stack": [said], "setup": [said],
            **{part: [said | {"name": text}] for part in ("features", "flow", "ideas", "modules")},
            "reading_order": [{"path": path, "reason": text}],
        },
        "architecture": {
            "mermaid": 'flowchart TB\n  F1["a"]\n', "nodes": [{"id": "F1", "path": path, "label": text, "group": text}],
            "arrows": [{"source": "F1", "target": "F1", "label": text, "exact": False, "evidence": [edge, edge | {"kind": "http"}]}],
        },
        "explanation": {
            "topics": [
                {"name": text, "question": text, "in_short": said, "files": [path],
                 "sections": [{"heading": text, "paragraphs": [said]}]},
            ],
            "missing": [text],
        },
        "review": {
            "findings": [finding(label, ok, text, path=path) for label, ok in
                         [("LIKELY", True), ("LIKELY", False), ("DESIGN NOTE", False), ("REJECTED", False)]],
            "scanners": [{"name": "Ruff", "status": "skipped", "detail": text}],
            "reviewed": [path], "partly_reviewed": [], "not_reviewed": [path],
        },
    } | changes  # fmt: skip


def unfinished(text):
    """An analysis in which every step failed, for the same reason."""
    body = analysis(status="partial", summary=None, architecture=None, explanation=None, review=None)
    body["stages"] = [stage | {"status": "failed", "detail": text} for stage in body["stages"]]
    return body


def read(body):
    return PdfReader(BytesIO(write_pdf(body)))


def text_of(pdf):
    """All words, without the places where a line ends."""
    return " ".join(" ".join(page.extract_text() for page in pdf.pages).split())


def chapters(pdf):
    """The side bar of a PDF reader: every chapter with its sections."""
    found, entries = {}, pdf.outline
    for index, entry in enumerate(entries):
        if not isinstance(entry, list):
            inside = entries[index + 1] if index + 1 < len(entries) and isinstance(entries[index + 1], list) else []
            found[entry.title] = [one.title for one in inside if not isinstance(one, list)]
    return found


def links(pdf):
    """Every web address that a click could open."""
    actions = [note.get_object().get("/A", {}) for page in pdf.pages for note in page.get("/Annots", [])]
    assert all(action.get("/S", "/URI") == "/URI" for action in actions)  # nothing starts a program or a script
    return {action["/URI"] for action in actions if "/URI" in action}


# --- safe text ---


@pytest.mark.parametrize("text", HOSTILE)
def test_text_stays_text(text):
    paragraph = Paragraph(plain(text), BODY)
    shown = " ".join(paragraph.getPlainText(identify=True).split())
    assert shown == " ".join("".join(char if char.isprintable() else " " for char in text).split()).replace("`", "") or "`" in text
    assert not any(getattr(part, "link", None) or getattr(part, "cbDefn", None) for part in paragraph.frags)


def test_code_names_look_like_code():
    def in_code(text):
        return [part.text for part in Paragraph(plain(text), BODY).frags if part.fontName == "Code"]

    assert in_code("Call `run all` or load_file(), then (app/my_file.py).") == ["run all", "load_file()", "app/my_file.py"]
    assert in_code("_really_ good, 5 < 6 & more") == []


def test_no_character_disappears():
    text = "Total ≥ 5 → жук 計算 done"
    assert Paragraph(plain(text), BODY).getPlainText(identify=True) == text  # with the help of other fonts
    assert Paragraph(plain("party \U0001f389!"), BODY).getPlainText(identify=True) == "party □!"  # no font has it


def test_code_keeps_its_lines_and_numbers():
    lines = code_block("    if a < b:\n        go('<b>')\n\n    " + "x" * 200, 9).getPlainText(identify=True).split("\n")
    assert [line.split() for line in lines[:3]] == [["9", "if", "a", "<", "b:"], ["10", "go('<b>')"], ["11"]]
    assert lines[1].startswith("  10      go(")  # the shared spaces are gone, the others stay
    assert lines[3].split()[0] == "12" and "".join(lines[3:]).count("x") == 200 and lines[4].split()[0].startswith("x")


# --- links and sources ---


def test_a_link_leads_to_the_lines_of_that_commit():
    assert address(REPO, SHA, place("src/app/main.py", 3, 9)) == f"{REPO}/blob/{SHA}/src/app/main.py#L3-L9"
    assert address(REPO, SHA, place("a.py", 4, 4)) == f"{REPO}/blob/{SHA}/a.py#L4"
    assert address(REPO, SHA, {"path": "src/app/main.py"}) == f"{REPO}/blob/{SHA}/src/app/main.py"


def test_github_shows_lines_of_a_page_only_as_plain_text():
    assert address(REPO, SHA, place("README.md")).endswith("/README.md?plain=1#L1-L2")
    assert address(REPO, SHA, {"path": "README.md"}).endswith("/README.md")


@pytest.mark.parametrize("path", ['a"><a href="https://evil.example">.py', "a`b #?&.py", "ü/%2e%2e/x y.py", "<b>.py"])
def test_a_strange_file_name_stays_inside_its_link(path):
    pdf = read(analysis(path=path))
    assert all(one.startswith((f"{REPO}/blob/{SHA}/", f"{REPO}/tree/")) and '"' not in one for one in links(pdf))
    assert address(REPO, SHA, place(path)) in links(pdf)


def test_every_place_gets_one_number_and_neighbours_are_joined():
    sources = Sources(REPO, SHA)
    many = [place(start=line, end=line) for line in (1, 2, 3)]
    assert Paragraph("x" + sources.cite(many), BODY).getPlainText(identify=True).split() == ["x", "1–3"]
    assert Paragraph("x" + sources.cite([place("b.py"), many[1]]), BODY).getPlainText(identify=True).split() == ["x", "2,", "4"]
    assert sources.cite([]) == ""
    rows = [row.getPlainText(identify=True).split() for row in sources.write()]
    assert rows[1] == ["2", "app/main.py,", "line", "2"] and rows[3] == ["4", "b.py,", "lines", "1", "to", "2"]


# --- the whole report ---


def test_the_report_has_all_parts_and_says_how_it_was_made():
    pdf = read(analysis())
    text = text_of(pdf)
    assert list(chapters(pdf)) == ["Summary", "Architecture", "Explanation", "Review", "Files", "Sources"]
    assert pdf.metadata.title == "RepoLens report: someone/project"
    assert "27 December 2026" in text and "Complete" in text and "partial" not in text
    assert "The analysis took 1 min 5 s, with 12 model calls and 34,567 tokens." in text  # without the waiting time
    assert "Nothing was run." in text and "come from reading the code, not from running it" in text
    assert "confirmed" not in text.lower() and "proven" not in text.lower()
    assert "1 file read, 1 skipped." in text


def test_the_summary_begins_with_what_and_why_and_ends_with_the_code():
    body = analysis()
    pdf = read(body)
    assert chapters(pdf)["Summary"] == [
        "What it does", "The problem it solves", "What you can do with it", "How it works", "The ideas behind it", "Good to know",
        "Main parts", "Built with", "Set it up", "Where to start reading",
    ]  # fmt: skip
    assert "The repository does not name this problem itself." in text_of(pdf)
    body["summary"]["problem_is_stated"] = True
    assert "does not name this problem" not in text_of(read(body))


def test_an_older_explanation_without_short_answers_is_written():
    body = analysis()
    [topic] = body["explanation"]["topics"]
    with_answer = text_of(read(body)).count("Some text.")
    del topic["in_short"], topic["question"]
    assert text_of(read(body)).count("Some text.") == with_answer - 1


def test_what_is_uncertain_or_missing_is_said_beside_it():
    body = analysis()
    body["explanation"]["missing"] = ["Search", "Chat"]
    [arrow] = body["architecture"]["arrows"]
    body["architecture"]["arrows"] = [arrow, arrow | {"exact": True}]
    text = text_of(read(body))
    assert "Not explained: Search, Chat." in text
    assert text.count("Likely, matched by name only") == 1  # only the first arrow


def test_findings_are_grouped_and_the_rejected_ones_come_last():
    pdf = read(analysis())
    assert chapters(pdf)["Review"] == ["Likely problems (1)", "Not verified (1)", "Design notes (1)", "Rejected (1)", "What was checked"]
    text = text_of(pdf)
    assert text.count("Not tested") == 3 and text.count("1 a = 1 2 b = 2") == 3  # the code itself, but not for the rejected one
    assert text.count("A second model could not disprove this") == 1 and text.count("A second model could not decide") == 1


@pytest.mark.parametrize("body", [analysis, unfinished])
def test_no_text_from_a_model_can_add_anything_to_the_report(body):
    """The same places are filled once with harmless and once with hostile text. Only the words may differ."""
    harmless = read(body("Harmless."))
    for text in HOSTILE:
        pdf = read(body(text))
        assert links(pdf) == links(harmless)
        assert list(chapters(pdf)) == list(chapters(harmless))
        assert not any(page.images for page in pdf.pages)
    assert "<script>alert(1)</script>" in text_of(read(body(HOSTILE[0])))


def test_a_partial_report_says_what_is_missing():
    body = analysis(status="partial", architecture=None, explanation=None)
    body["stages"] = copy.deepcopy(body["stages"])
    states = {"architecture": ("failed", "No model answered."), "verify": ("partial", "3 of 9 checked."), "explanation": ("done", "No code.")}
    for stage in body["stages"]:
        stage["status"], stage["detail"] = states.get(stage["name"], ("done", ""))
    text = text_of(read(body))
    assert "This result is partial These parts are not finished:" in text
    assert "Architecture: No model answered. Second check of the findings: 3 of 9 checked." in text
    assert "Not available. No model answered." in text and "Not available. No code." in text


def test_an_older_analysis_still_has_a_report():
    """Results stay in the database when RepoLens gets a new part, which they then lack."""
    body = analysis(explanation=None)
    body["stages"] = [stage for stage in body["stages"] if stage["name"] not in ("explanation", "verify")]
    body["review"]["findings"] = [finding(verified=False)]
    del body["review"]["findings"][0]["check"]
    for part in ("problem", "problem_is_stated", "features", "flow", "ideas", "limits"):
        del body["summary"][part]
    pdf = read(body)
    assert chapters(pdf)["Summary"] == ["What it does", "Main parts", "Built with", "Set it up", "Where to start reading"]
    assert "Not available. RepoLens did not have this part yet" in text_of(pdf) and chapters(pdf)["Review"][0] == "Not verified (1)"


def test_a_long_list_of_files_is_cut_and_says_so():
    body = analysis()
    body["review"]["not_reviewed"] = [f"f{n}.py" for n in range(130)]
    text = text_of(read(body))
    assert "Not read by the model (130):" in text and "and 30 more" in text
    assert "f99.py" in text and "f100.py" not in text


# --- the diagram ---


def make_diagram(arrows, group="Group"):
    names = sorted({name for arrow in arrows for name in arrow})
    return {
        "nodes": [{"id": name, "path": f"src/{name}.py", "label": f"Part {name}", "group": group} for name in names],
        "arrows": [{"source": a, "target": b, "label": "", "exact": True, "evidence": []} for a, b in arrows],
    }


def test_who_uses_others_stands_left_of_what_it_uses():
    assert drawing.choose_columns(list("abcd"), [("a", "b"), ("b", "c"), ("a", "c"), ("d", "c")]) == {"a": 0, "b": 1, "c": 2, "d": 1}
    assert drawing.choose_columns(list("ab"), [("a", "b"), ("b", "a")]) in ({"a": 0, "b": 1}, {"a": 1, "b": 0})  # a circle


def test_a_long_arrow_goes_between_the_boxes():
    column = {"a": 0, "b": 1, "c": 2}
    assert drawing.add_stops([("a", "c"), ("c", "a")], column) == [["a", ("a", "c", 1), "c"], ["c", ("c", "a", 1), "a"]]


def test_the_boxes_are_sorted_so_that_arrows_do_not_cross():
    links_between = {("a", "y"), ("b", "x")}
    assert drawing.crossings([["a", "b"], ["x", "y"]], links_between) == 1
    assert drawing.crossings(drawing.sort_columns([["a", "b"], ["x", "y"]], links_between, {}), links_between) == 0


@pytest.mark.parametrize("arrows", [
    [("a", "b")],
    [("a", "b"), ("b", "c"), ("c", "a"), ("a", "a")],
    [("a", f"n{n}") for n in range(20)] + [(f"n{n}", "z") for n in range(20)],
    [(f"n{n}", f"n{n + 1}") for n in range(9)] + [("n0", "n9")],
])  # fmt: skip
def test_every_diagram_fits_on_its_page_without_boxes_on_top_of_each_other(arrows):
    picture = drawing.Diagram(make_diagram(arrows), {}, lambda source: source["path"])
    width, height = (742, 475) if picture.is_wide else (495, 720)
    assert picture.wrap(width, height)[1] <= height
    for items in picture.columns:
        boxes = sorted((picture.boxes[item][1], picture.boxes[item][2]) for item in items)
        assert all(y + tall <= below for (y, tall), (below, _) in zip(boxes, boxes[1:], strict=False))
    right = max(x for x, _, _ in picture.boxes.values()) + picture.box_width
    assert right <= width + 0.01 and min(x for x, _, _ in picture.boxes.values()) >= -0.01
    pdf = read(analysis(architecture=make_diagram(arrows)))
    assert "Part a" in text_of(pdf) or "Part n0" in text_of(pdf)
