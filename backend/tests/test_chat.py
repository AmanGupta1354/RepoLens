"""Tests for chat answers. A citation the model could not have seen must never reach the user."""

import json

import pytest

from fakes import FakeModels
from repolens.chat import chat
from repolens.chat.citations import check_citations
from repolens.chat.statements import load_statements, pick_statements
from repolens.db import Database
from repolens.llm.router import LlmRouter
from repolens.search.chunks import Chunk
from test_limits import FakeClock

SHOWN = [
    Chunk("src/app.py", "main", "function", 10, 20, "\n".join("abcdefghijk")),
    Chunk("app/[id]/page.tsx", "Page", "function", 1, 5, "a\nb\nc\nd\ne"),
    Chunk("Dockerfile", "", "text", 1, 3, "a\nb\nc"),
]


@pytest.mark.parametrize(
    ("answer", "text", "places"),
    [
        ("It starts [src/app.py:10-12].", "It starts ⟦1⟧.", [("src/app.py", 10, 12)]),
        ("One line [src/app.py:11]", "One line ⟦1⟧", [("src/app.py", 11, 11)]),
        ("[`src/app.py`:L10-L12] [src/app.py:10–12]", "⟦1⟧ ⟦1⟧", [("src/app.py", 10, 12)]),
        ("Short path 【app.py:10-12】", "Short path ⟦1⟧", [("src/app.py", 10, 12)]),
        ("Two [src/app.py:10-11, Dockerfile:2]", "Two ⟦1⟧⟦2⟧", [("src/app.py", 10, 11), ("Dockerfile", 2, 2)]),
        ("Same file [src/app.py:10-11, 15]", "Same file ⟦1⟧⟦2⟧", [("src/app.py", 10, 11), ("src/app.py", 15, 15)]),
        ("Next [app/[id]/page.tsx:2-3]", "Next ⟦1⟧", [("app/[id]/page.tsx", 2, 3)]),
        ("Partly seen [src/app.py:15-90]", "Partly seen ⟦1⟧", [("src/app.py", 15, 20)]),
        ("Whole header 【src/app.py (main):11-12】", "Whole header ⟦1⟧", [("src/app.py", 11, 12)]),
        ("Only the header [src/app.py (main)].", "Only the header ⟦1⟧.", [("src/app.py", 10, 20)]),
        ("Two [src/app.py (main):10; app/[id]/page.tsx (Page):2]", "Two ⟦1⟧⟦2⟧", [("src/app.py", 10, 10), ("app/[id]/page.tsx", 2, 2)]),
        ("Header of nothing [src/ghost.py (main):1-2].", "Header of nothing.", []),
        ("Not shown [src/app.py:30-40].", "Not shown.", []),
        ("Invented [src/ghost.py:1-2].", "Invented.", []),
        ("Fake marker ⟦7⟧", "Fake marker 7", []),
        ("With a note [src/app.py:10-12 (model conclusion)].", "With a note ⟦1⟧.", [("src/app.py", 10, 12)]),
        ("Cut off [src/app.py:10]. Then [src/app.py:11, src/ap", "Cut off ⟦1⟧. Then", [("src/app.py", 10, 10)]),
        ("Run `python -m venv .venv` [Dockerfile:1] .", "Run `python -m venv .venv` ⟦1⟧ .", [("Dockerfile", 1, 1)]),
        ("A slice items[1:2] and list[0]", "A slice items[1:2] and list[0]", []),
    ],
)
def test_citations(answer, text, places):
    result, citations = check_citations(answer, SHOWN)
    assert result == text
    assert [(c["path"], c["start"], c["end"]) for c in citations] == places


class Retriever:
    """Returns fixed code and remembers what was searched for."""

    def __init__(self, chunks=SHOWN):
        self.chunks, self.searches = chunks, []

    def find(self, analysis_id, question, budget, max_tokens):
        self.searches.append(question)
        return self.chunks


class Room:
    def __init__(self, settings, tmp_path):
        self.db, self.models, clock = Database(tmp_path / "test.db"), FakeModels(settings), FakeClock()
        self.router = LlmRouter(settings, self.db, self.models.client(), clock, clock.sleep)
        self.retriever = Retriever()
        self.db.create_analysis("one", "o", "r", "a" * 40, "hash", [])

    def ask(self, question, answer="Yes [src/app.py:10-12]."):
        self.models.chat = lambda user: answer
        return chat.ask(self.db, self.router, self.retriever, "one", question)

    def last_prompt(self):
        return self.models.requests[-1][1]["messages"][1]["content"]


@pytest.fixture
def room(settings, tmp_path):
    return Room(settings, tmp_path)


@pytest.mark.parametrize("answer", ["NOT_FOUND", "Probably Flask.", "It is here [src/ghost.py:1-2].", "NOT_FOUND [src/app.py:10]"])
def test_an_answer_without_a_real_source_is_not_shown(room, answer):
    result = room.ask("What web framework is this?", answer)
    assert (result["answered"], result["answer"], result["citations"]) == (False, chat.NOT_FOUND, [])


def test_an_answer_may_mention_a_name_with_not_found_in_it(room):
    result = room.ask("What happens without a user?", "It returns `HTTP_404_NOT_FOUND` [src/app.py:10-12].")
    assert (result["answered"], result["answer"]) == (True, "It returns `HTTP_404_NOT_FOUND` ⟦1⟧.")


def test_a_shortened_path_that_fits_two_files_is_no_source():
    shown = [Chunk(f"{folder}/util.py", "", "text", 1, 2, "a\nb") for folder in ("app", "web")]
    assert check_citations("Here [util.py:1].", shown) == ("Here.", [])
    assert check_citations("Here [web/util.py:1].", shown)[1] == [{"path": "web/util.py", "start": 1, "end": 1}]


def test_nothing_found_means_no_model_call(room):
    room.retriever.chunks = []
    assert room.ask("Anything?")["answered"] is False and room.models.requests == []


def test_the_model_sees_numbered_code_in_a_data_block(room):
    room.ask("How does main start?")
    prompt = room.last_prompt().split("Code excerpts:")[1]
    assert "=== src/app.py (main) ===\n10| a\n11| b" in prompt
    assert prompt.index("<repo-data") < prompt.index("10| a") < prompt.index("</repo-data") < prompt.index("Question: How")


def test_a_short_follow_up_is_searched_together_with_the_question_before(room):
    room.ask("How does main parse arguments?")
    room.ask("And who calls it?")
    assert room.retriever.searches[1] == "How does main parse arguments?\nAnd who calls it?"
    room.ask("Where is the invoice total rounded and stored?")
    assert room.retriever.searches[2] == "Where is the invoice total rounded and stored?"


def test_history_is_sent_without_old_citation_marks(room):
    assert "⟦1⟧" in room.ask("How does main start?")["answer"]
    room.ask("And then?")
    assert "Q: How does main start?\nA: Yes." in room.last_prompt() and "⟦" not in room.last_prompt()


# --- the statements of the report ---


def item(text, path="lib/mood.ts", start=3, end=9, **more):
    return {"text": text, "sources": [{"path": path, "start": start, "end": end}], **more}


SUMMARY = {
    "overview": [item("A diary for moods.")],
    "problem": [item("Feelings pass without being noticed.", start=20, end=22)],
    "problem_is_stated": False,
    "features": [item("The user picks a mood.", name="Pick"), item("A calendar shows the month.", name="Look back")],
    "flow": [item("Open the picker.", name="First"), item("Save the mood.", name="Then")],
    "stack": [{"text": "It uses React.", "sources": [{"path": "package.json", "start": None, "end": None}]}],
}
EXPLANATION = {
    "topics": [
        {
            "name": "Looking back",
            "in_short": item("The month in colours."),
            "sections": [{"heading": "Counting days", "paragraphs": [item("A streak is calculated from days in a row.", "lib/streak.ts")]}],
        }
    ]
}


@pytest.fixture
def report(room):
    room.db.save_artifact("one", "summary", json.dumps(SUMMARY))
    room.db.save_artifact("one", "explanation", json.dumps(EXPLANATION))
    return room


def test_purpose_can_be_answered_when_no_code_says_it(report):
    report.retriever.chunks = []
    result = report.ask("What problem does it solve?", "Feelings pass unnoticed [lib/mood.ts:20-22].")
    assert (result["answered"], result["citations"]) == (True, [{"path": "lib/mood.ts", "start": 20, "end": 22}])
    assert "- A diary for moods. [lib/mood.ts:3-9]" in report.last_prompt()


def test_the_model_learns_when_the_problem_was_only_concluded(report):
    result = report.ask("What problem does it solve?", "(concluded) Feelings pass [lib/mood.ts:20].")
    assert "- (concluded) Feelings pass without being noticed." in report.last_prompt()
    assert result["answer"] == "Feelings pass ⟦1⟧."  # the mark is only for the model
    report.db.save_artifact("one", "summary", json.dumps(SUMMARY | {"problem_is_stated": True}))
    report.ask("What problem does it really solve?")
    assert "- Feelings pass without being noticed." in report.last_prompt()


def test_statements_stand_in_a_data_block_beside_the_code(report):
    report.ask("How does main start?")
    prompt = report.last_prompt()
    before, statements, code = prompt.split("<repo-data")
    assert "A diary for moods." in statements and "10| a" in code and "Question: How does main start?" in code


def test_lines_behind_a_statement_that_was_not_shown_are_no_source(report):
    result = report.ask("Why is the sky blue?", "By days in a row [lib/streak.ts:3-9].")
    assert "streak" not in report.last_prompt() and result["answered"] is False


@pytest.mark.parametrize(
    ("question", "found"),
    [
        ("How are streaks calculated?", ["A streak is calculated from days in a row."]),  # other forms of the same words
        ("What are the features?", ["Pick: The user picks a mood.", "Look back: A calendar shows the month."]),
        ("How does it work, step by step?", ["First: Open the picker.", "Then: Save the mood."]),
        ("What is this?", []),
        ('Is "OR" a* NEAR( word?', []),  # nothing in a question is search syntax
    ],
)
def test_statements_that_fit_the_question_are_added(report, question, found):
    picked = pick_statements(load_statements(report.db, "one"), question, 1000)
    assert [one.text for one in picked] == ["A diary for moods.", "(concluded) Feelings pass without being noticed.", *found]


def test_statements_stay_inside_their_limit(report):
    statements = load_statements(report.db, "one")
    assert len(pick_statements(statements, "What are the features?", 60)) < 4
    assert pick_statements(statements, "What are the features?", 5) == []


def test_statements_without_lines_and_missing_parts_are_left_out(room):
    assert load_statements(room.db, "one") == []  # the analysis may still run
    room.db.save_artifact("one", "summary", json.dumps({"overview": [item("Old.")], "stack": SUMMARY["stack"]}))
    room.db.save_artifact("one", "explanation", json.dumps({"topics": [{"name": "Old", "sections": []}]}))
    assert [one.text for one in load_statements(room.db, "one")] == ["Old."]
