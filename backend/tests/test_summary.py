"""Tests for file notes and the overview. Statements without a real source must disappear."""

import json

import pytest
from pydantic import ValidationError

from fakes import FakeModels, short_story
from repolens.db import Database
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.summary.material import collect
from repolens.summary.notes import MAX_CALLS, TOKENS_PER_CALL, pack_files, write_notes
from repolens.summary.sources import Place, Source, SourceBook, count_lines, has_only_real_names, name_files
from repolens.summary.summary import Facts, Story, SummaryRejected, check_facts, check_story, write_summary
from test_limits import FakeClock

BOOK = SourceBook({"F1": "a.py", "D1": "README.md"}, {"a.py": 10, "README.md": 3})


@pytest.fixture
def models(settings):
    return FakeModels(settings)


@pytest.fixture
def router(settings, models, tmp_path):
    clock = FakeClock()
    return LlmRouter(settings, Database(tmp_path / "test.db"), models.client(), clock, clock.sleep)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (Source(file="F1", start=2, end=5), [Place("a.py", 2, 5)]),
        (Source(file="F1", start=4), [Place("a.py", 4, 4)]),
        (Source(file="[D1]"), [Place("README.md")]),
        (Source(file="F1", start=8, end=99), [Place("a.py")]),  # impossible lines: cite the file only
        (Source(file="F1", start=5, end=2), [Place("a.py")]),
        (Source(file="F1", start=0, end=2), [Place("a.py")]),
        (Source(file="F9", start=1, end=2), []),  # no such file
        (Source(file="a.py", start=1, end=2), [Place("a.py", 1, 2)]),  # an exact path is as good as an ID
        (Source(file="b.py"), []),
    ],
)
def test_only_real_places_are_cited(source, expected):
    assert BOOK.check([source]) == expected


@pytest.mark.parametrize(("text", "lines"), [("", 0), ("a", 1), ("a\n", 1), ("a\nb", 2), ("a\nb\n", 2), ("a\n\n", 2)])
def test_the_break_at_the_end_does_not_start_another_line(text, lines):
    assert count_lines(text) == lines


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("It calls `F1`, then F2.", "It calls `a.py`, then F2."),  # F2 is no file here
        ("The score rises [F1:3-9, D1].", "The score rises."),  # the source stands beside the text anyway
        ("The score rises. (F1) It falls (`F1:3-9`; D1).", "The score rises. It falls."),
        ("The F1 score is the mean.", "The F1 score is the mean."),
        ("It adds (see F1).", "It adds (see `a.py`)."),
        ("See items [1] and [F1x].", "See items [1] and [F1x]."),
    ],
)
def test_ids_become_file_names(text, expected):
    assert name_files(text, {"F1": "src/a.py", "D1": "README.md"}) == expected


def test_only_names_that_were_shown_may_be_used():
    assert has_only_real_names("`Save_order(order)` writes a file.", "def save_order(order):")
    assert not has_only_real_names("Then refund_order runs.", "def save_order(order):")


# --- the opening page ---

REAL = {"text": "Real.", "sources": [{"file": "F1", "start": 1, "end": 2}, {"file": "F88"}]}
MADE_UP = {"text": "Made up.", "sources": [{"file": "F77"}]}


def test_statements_without_a_real_source_are_dropped():
    raw = Story.model_validate(
        short_story(
            overview=[REAL, MADE_UP, {"text": "No source.", "sources": []}],
            features=[MADE_UP | {"name": "Ghost"}],
            ideas=[REAL | {"name": "Sum", "text": "`add_all` adds up."}, REAL | {"name": "Sum", "text": "`refund_all` pays."}],
        )
    )
    story, dropped = check_story(raw, BOOK, "def add_all(items):")
    assert [one["text"] for one in story["overview"]] == ["Real."]
    assert story["overview"][0]["sources"] == [{"path": "a.py", "start": 1, "end": 2}]
    assert story["features"] == [] and [one["text"] for one in story["ideas"]] == ["`add_all` adds up."]
    assert (dropped, story["problem_is_stated"]) == (4, False)


def test_a_summary_with_no_real_source_is_refused():
    with pytest.raises(SummaryRejected):
        check_story(Story.model_validate(short_story(overview=[MADE_UP] * 3)), BOOK, "")


def test_facts_without_a_real_source_are_dropped():
    order = [{"file": "F1", "reason": "x"}, {"file": "F1", "reason": "again"}, {"file": "F5", "reason": "y"}]
    raw = Facts.model_validate({"modules": [MADE_UP | {"name": "Ghost"}], "stack": [REAL], "setup": [], "reading_order": order})
    facts, dropped = check_facts(raw, BOOK, "")
    assert facts["modules"] == [] and len(facts["stack"]) == 1
    assert facts["reading_order"] == [{"path": "a.py", "reason": "x"}] and dropped == 2


def test_an_answer_inside_a_text_is_refused():
    """Seen live: Nemotron wrote the next paragraphs as JSON into the first one."""
    with pytest.raises(ValidationError, match="contains JSON"):
        Story.model_validate(short_story(overview=[REAL | {"text": 'One.\\n{"text": "Two.", "sources": [{"file": "F1"}]}'}]))


CHAPTERS = [
    {
        "name": "Adding", "question": "How?", "files": ["a.py"],
        "in_short": {"text": "It adds.", "sources": [{"path": "a.py", "start": 1, "end": 2}]},
        "sections": [{"heading": "The sum", "paragraphs": [{"text": "One by one.", "sources": [{"path": "a.py", "start": 2, "end": 2}]}]}],
    }
]  # fmt: skip


def write(router, texts, chapters=(), calls=5):
    return write_summary(router, Budget(calls), "o/r", "F1 a.py", collect({"a.py": "F1"}, texts), list(chapters), texts)


def requests_of(models):
    """The user messages by the kind of request: 'story' and 'facts' run at the same time."""
    users = [body["messages"][1]["content"] for _, body in models.requests]
    return {("story" if "Finished chapters" in user else "facts"): user for user in users}


def test_the_story_is_written_from_the_chapters_and_the_documents(router, models):
    write(router, {"a.py": "x\ny\n", "README.md": "# Hi\nText"}, CHAPTERS)
    asked = requests_of(models)
    assert "# Adding\nIt adds. [F1:1-2]\n## The sum\nOne by one. [F1:2-2]" in asked["story"]
    for user in asked.values():
        assert "=== D1 README.md ===\n1| # Hi\n2| Text" in user and user.count("<repo-data id=") == user.count("</repo-data")
    assert "F1 a.py" in asked["facts"]


def test_the_story_stays_when_the_facts_fail(router, models):
    models.summary = lambda user: "I cannot do that."
    summary, _, problem = write(router, {"a.py": "x\ny\n"}, calls=20)
    assert len(summary["overview"]) == 3 and "No model could answer" in problem
    assert [summary[part] for part in ("modules", "stack", "setup", "reading_order")] == [[], [], [], []]


def test_a_source_cannot_reach_past_the_last_line(router, models):
    past, inside = ({"text": "Real.", "sources": [{"file": "D1", "start": 1, "end": end}]} for end in (3, 2))
    models.story = lambda user: json.dumps(short_story(overview=[past, inside]))
    summary, _, _ = write(router, {"a.py": "x\ny\n", "README.md": "# Hi\nText\n"})
    assert "3| " not in requests_of(models)["story"]  # or the model would cite it
    assert [one["sources"] for one in summary["overview"]] == [
        [{"path": "README.md", "start": None, "end": None}], [{"path": "README.md", "start": 1, "end": 2}],
    ]  # fmt: skip


# --- notes ---


def test_files_are_packed_by_importance_and_the_rest_left_out():
    texts = {f"{i}.py": "x" * 6000 for i in range(60)} | {"empty.py": "  \n"}
    batches = pack_files(list(texts), texts)
    assert len(batches) == MAX_CALLS and batches[0][0][0] == "0.py"
    assert all(sum(len(t) for _, t in batch) / 4 <= TOKENS_PER_CALL for batch in batches)
    assert min(len(batch) for batch in batches) > 1  # every batch is filled, not only the first one
    assert pack_files([], {}) == []


def test_notes_for_files_that_were_not_asked_about_are_ignored(router, models):
    models.notes = lambda user: json.dumps({"notes": [{"file": "F1", "note": " Adds\n numbers "}, {"file": "F9", "note": "?"}]})
    assert write_notes(router, Budget(5), {"a.py": "F1"}, {"a.py": "x = 1"}) == ({"a.py": "Adds numbers"}, None)


def test_notes_may_name_files_by_path(router, models):
    """Seen live: Flash-Lite writes the path even when asked for the ID."""
    models.notes = lambda user: json.dumps({"notes": [{"file": "a.py", "note": "Adds"}, {"file": "ghost.py", "note": "?"}]})
    assert write_notes(router, Budget(5), {"a.py": "F1"}, {"a.py": "x = 1"}) == ({"a.py": "Adds"}, None)


def test_notes_that_match_nothing_are_reported(router, models):
    models.notes = lambda user: json.dumps({"notes": [{"file": "ghost.py", "note": "?"}]})
    notes, problem = write_notes(router, Budget(5), {"a.py": "F1"}, {"a.py": "x = 1"})
    assert notes == {} and "did not match any file" in problem


def test_some_notes_are_better_than_none(router):
    texts = {f"{i}.py": "x" * 6000 for i in range(20)}
    ids = {path: f"F{i}" for i, path in enumerate(texts)}
    notes, problem = write_notes(router, Budget(2), ids, texts)  # needs 4 calls, has 2
    assert 0 < len(notes) < 20 and "limit of 2" in problem
