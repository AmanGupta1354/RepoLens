"""The Markdown report. A real Markdown parser reads it, to see what a viewer would show."""

import copy
from pathlib import Path

import pytest
from markdown_it import MarkdownIt

from repolens.report.markdown import write_report
from repolens.report.safe_text import code, code_block, link, plain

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
            {"path": path, "language": "python", "skip_reason": None, "note": text},
            {"path": "logo.png", "language": None, "skip_reason": "binary or image", "note": None},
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


def tokens(markdown):
    """All parts that a viewer would see, including those inside paragraphs."""
    found = MarkdownIt("gfm-like", {"linkify": False}).parse(markdown)
    return [one for token in found for one in [token, *(token.children or [])]]


def headings(markdown):
    found = tokens(markdown)
    return [(one.tag, found[i + 1].content) for i, one in enumerate(found) if one.type == "heading_open"]


def shown(text):
    """What a viewer shows for the text, without its looks."""
    return "".join(one.content for one in tokens(plain(text)) if one.type in ("text", "text_special", "code_inline"))


# --- safe text ---


@pytest.mark.parametrize("text", HOSTILE)
def test_text_stays_text(text):
    found = tokens(plain(text))
    assert {one.type for one in found} <= {"paragraph_open", "paragraph_close", "inline", "text", "text_special", "code_inline"}
    outside_code = "".join(one.content for one in found if one.type in ("text", "text_special"))
    assert not any(mark in outside_code for mark in ("://", "www.", "@", "$"))  # GitHub changes these


@pytest.mark.parametrize("text", ["a < b && c > d", "100% of *args and **kwargs", "C# is 1.5x \\ faster", "5. five", "Fine, [really]!", "R&D, &lt;b&gt; and &#60;"])
def test_text_is_shown_as_it_was_written(text):
    assert shown(text) == text


def test_code_names_look_like_code():
    assert plain("Call `run all` or load_file(), then (app/my_file.py).") == (
        "Call `run all` or `load_file()`, then (`app/my_file.py`)."
    )
    assert plain("_really_ good") == r"\_really\_ good"
    assert plain("@app.get, at http://localhost:5173.") == "`@app.get`, at `http://localhost:5173`."


@pytest.mark.parametrize("text", ["a`b", "``", "`x`", "a ``` b", "plain"])
def test_code_cannot_be_closed_early(text):
    [found] = [one for one in tokens(code(text)) if one.type == "code_inline"]
    assert found.content == text


def test_a_code_block_cannot_be_closed_early():
    text = "```\n<b>out</b>\n````\n# still code"
    [block] = tokens(code_block(text, "python"))
    assert (block.type, block.info, block.content) == ("fence", "python", text + "\n")


# --- links ---


def test_a_link_leads_to_the_lines_of_that_commit():
    assert link(REPO, SHA, place("src/app/main.py", 3, 9)) == f"[`app/main.py:3-9`]({REPO}/blob/{SHA}/src/app/main.py#L3-L9)"
    assert link(REPO, SHA, place("a.py", 4, 4)).endswith("`a.py:4`]" + f"({REPO}/blob/{SHA}/a.py#L4)")
    assert link(REPO, SHA, {"path": "src/app/main.py"}, full=True) == f"[`src/app/main.py`]({REPO}/blob/{SHA}/src/app/main.py)"


def test_github_shows_lines_of_a_page_only_as_plain_text():
    assert link(REPO, SHA, place("README.md")).endswith("/README.md?plain=1#L1-L2)")
    assert link(REPO, SHA, {"path": "README.md"}).endswith("/README.md)")


@pytest.mark.parametrize("path", ["a) [x](https://evil.example).py", "a`b #?&.py", "ü/%2e%2e/x y.py", "<b>.py"])
def test_a_strange_file_name_stays_inside_its_link(path):
    links = [one.attrs["href"] for one in tokens(link(REPO, SHA, place(path), full=True)) if one.type == "link_open"]
    assert len(links) == 1 and links[0].startswith(f"{REPO}/blob/{SHA}/") and links[0].endswith("#L1-L2")
    [name] = [one.content for one in tokens(link(REPO, SHA, place(path), full=True)) if one.type == "code_inline"]
    assert name == f"{path}:1-2"


# --- the whole report ---


def test_the_report_has_all_parts_and_says_how_it_was_made():
    report = write_report(analysis())
    assert headings(report)[0] == ("h1", "RepoLens report: project")
    assert [text for tag, text in headings(report) if tag == "h2"] == ["Overview", "Architecture", "Explanation", "Review", "Files"]
    assert "Result: complete" in report and "partial" not in report
    assert "Analysed on 27 December 2026 in 1 min 5 s, with 12 model calls and 34,567 tokens" in report  # without the waiting time
    assert "Nothing was run." in report and "come from reading the code, not from running it" in report
    assert "CONFIRMED" not in report
    assert "1 file read, 1 skipped." in report


def test_the_overview_begins_with_what_and_why_and_ends_with_the_code():
    body = analysis()
    parts = [text for tag, text in headings(write_report(body)) if tag == "h3"]
    assert parts[:9] == [
        "The problem it solves", "What you can do with it", "How it works", "The ideas behind it", "Good to know",
        "Main parts", "Built with", "Set it up", "Where to start reading",
    ]  # fmt: skip
    assert "The repository does not name this problem itself." in write_report(body)
    body["summary"]["problem_is_stated"] = True
    assert "does not name this problem" not in write_report(body)


def test_an_older_explanation_without_short_answers_is_written():
    body = analysis()
    [topic] = body["explanation"]["topics"]
    with_answer = write_report(body).count("Some text.")
    del topic["in_short"], topic["question"]
    assert write_report(body).count("Some text.") == with_answer - 1


def test_what_is_uncertain_or_missing_is_said_beside_it():
    body = analysis()
    body["explanation"]["missing"] = ["Search", "Chat"]
    [arrow] = body["architecture"]["arrows"]
    body["architecture"]["arrows"] = [arrow, arrow | {"exact": True}]
    report = write_report(body)
    assert "Not explained: Search, Chat." in report
    assert report.count("Likely, matched by name only.") == 1  # only the first arrow


def test_findings_are_labelled_and_the_rejected_ones_come_last():
    report = write_report(analysis())
    assert [text for tag, text in headings(report) if tag == "h4" and text.startswith("[")] == [
        "[HIGH] [LIKELY] Some text.", "[HIGH] [LIKELY, not verified] Some text.", "[HIGH] [DESIGN NOTE] Some text.",
    ]  # fmt: skip
    assert "Likely problems: 1. Not verified: 1. Design notes: 1. Rejected: 1." in report
    assert report.index("### Design notes (1)") < report.index("### Rejected (1)")
    blocks = [one for one in tokens(report) if one.type == "fence" and one.info == "python"]
    assert len(blocks) == 3 and blocks[0].content == "a = 1\nb = 2\n"  # the code itself, but not for rejected ones


@pytest.mark.parametrize("text", HOSTILE)
def test_no_text_from_a_model_can_add_anything_to_the_report(text):
    """The same places are filled once with harmless and once with hostile text. Only the words may differ."""

    def looks(report):
        return [(one.type, one.tag, one.attrs) for one in tokens(report) if one.type not in ("text", "text_special", "code_inline")]

    for body in (analysis, unfinished):
        report = write_report(body(text))
        assert looks(report) == looks(write_report(body("Harmless.")))
        assert "evil" not in " ".join(str(one.attrs) for one in tokens(report))


def test_the_diagram_is_copied_and_hostile_labels_cannot_leave_it():
    text = (Path(__file__).parent / "samples" / "hostile.mmd").read_text(encoding="utf-8")
    drawn = analysis()["architecture"] | {"mermaid": text}
    [diagram] = [one for one in tokens(write_report(analysis(architecture=drawn))) if one.type == "fence" and one.info == "mermaid"]
    assert diagram.content == text


def test_a_partial_report_says_what_is_missing():
    body = analysis(status="partial", architecture=None, explanation=None)
    body["stages"] = copy.deepcopy(body["stages"])
    states = {"architecture": ("failed", "No model answered."), "verify": ("partial", "3 of 9 checked."), "explanation": ("done", "No code.")}
    for stage in body["stages"]:
        stage["status"], stage["detail"] = states.get(stage["name"], ("done", ""))
    report = write_report(body)
    assert "Result: partial" in report and "**This result is partial.** Not finished:" in report
    assert "- Architecture: No model answered.\n- Second check of the findings: 3 of 9 checked." in report
    assert "## Architecture\n\nNot available. No model answered." in report
    assert "## Explanation\n\nNot available. No code." in report


def test_an_older_analysis_still_has_a_report():
    """Results stay in the database when RepoLens gets a new part, which they then lack."""
    body = analysis(explanation=None)
    body["stages"] = [stage for stage in body["stages"] if stage["name"] not in ("explanation", "verify")]
    body["review"]["findings"] = [finding(verified=False)]
    del body["review"]["findings"][0]["check"]
    for part in ("problem", "problem_is_stated", "features", "flow", "ideas", "limits"):
        del body["summary"][part]
    report = write_report(body)
    assert [text for tag, text in headings(report)[1:5]] == ["Overview", "Main parts", "Built with", "Set it up"]
    assert "## Explanation\n\nNot available. RepoLens did not have this part yet" in report
    assert "[HIGH] [LIKELY, not verified] It breaks." in report


def test_a_long_list_of_files_is_cut_and_says_so():
    body = analysis()
    body["review"]["not_reviewed"] = [f"f{n}.py" for n in range(130)]
    report = write_report(body)
    assert "Not read by the model (130):" in report and "- and 30 more" in report
    assert "`f99.py`" in report and "`f100.py`" not in report
