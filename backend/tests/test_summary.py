"""Tests for file notes and the overview. Statements without a real source must disappear."""

import json

import pytest

from fakes import FakeModels
from repolens.db import Database
from repolens.llm.budget import Budget
from repolens.llm.router import LlmRouter
from repolens.summary.notes import MAX_CALLS, TOKENS_PER_CALL, pack_files, write_notes
from repolens.summary.sources import Place, Source, SourceBook, count_lines
from repolens.summary.summary import Summary, SummaryRejected, check_summary, pick_documents, write_summary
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


def summary(**changes):
    sentence = {"text": "Real.", "sources": [{"file": "F1", "start": 1, "end": 2}]}
    base = {"overview": [sentence] * 3, "stack": [], "setup": [], "modules": [], "reading_order": []}
    return Summary.model_validate(base | changes)


def test_statements_without_a_real_source_are_dropped():
    made_up = {"text": "Made up.", "sources": [{"file": "F77"}]}
    real = {"text": "Real.", "sources": [{"file": "F1"}, {"file": "F88"}]}
    result, dropped = check_summary(
        summary(
            overview=[real, made_up, {"text": "No source.", "sources": []}],
            modules=[{"name": "Ghost", **made_up}],
            reading_order=[{"file": "F1", "reason": "x"}, {"file": "F1", "reason": "again"}, {"file": "F5", "reason": "y"}],
        ),
        BOOK,
    )
    assert [s["text"] for s in result["overview"]] == ["Real."]
    assert result["overview"][0]["sources"] == [{"path": "a.py", "start": None, "end": None}]
    assert result["modules"] == [] and result["reading_order"] == [{"path": "a.py", "reason": "x"}]
    assert dropped == 4


def test_a_summary_with_no_real_source_is_refused():
    made_up = {"text": "Made up.", "sources": [{"file": "F77"}]}
    with pytest.raises(SummaryRejected):
        check_summary(summary(overview=[made_up] * 3), BOOK)


def test_main_readme_comes_before_other_documents():
    texts = dict.fromkeys(["web/README.md", "package.json", "src/app.py", "README.md", "web/package.json"], "")
    assert pick_documents(texts) == ["README.md", "package.json", "web/README.md", "web/package.json"]


def test_the_model_sees_numbered_documents_inside_a_data_block(router, models):
    write_summary(router, Budget(5), "o/r", "F1 a.py", {"a.py": "F1"}, {"a.py": "x\ny\n", "README.md": "# Hi\nText"})
    user = models.requests[0][1]["messages"][1]["content"]
    assert "=== D1 README.md ===\n1| # Hi\n2| Text" in user and user.count("<repo-data id=") == 2


def test_a_source_cannot_reach_past_the_last_line(router, models):
    past, inside = ({"text": "Real.", "sources": [{"file": "D1", "start": 1, "end": end}]} for end in (3, 2))
    models.summary = lambda user: summary(overview=[past, inside, inside]).model_dump_json()
    result, _ = write_summary(router, Budget(5), "o/r", "", {}, {"README.md": "# Hi\nText\n"})
    assert "3| " not in models.requests[0][1]["messages"][1]["content"]  # or the model would cite it
    assert [one["sources"] for one in result["overview"][:2]] == [
        [{"path": "README.md", "start": None, "end": None}], [{"path": "README.md", "start": 1, "end": 2}],
    ]  # fmt: skip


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
