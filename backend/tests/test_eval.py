"""Tests of the evaluation itself: a wrong key or a wrong count would make every reported number wrong."""

import json
import re

import pytest

import keys as eval_keys
import run_eval
from fakes import FakeModels, verdict_on
from keys import FIXTURES, Answer, Judged, Key, Question, Result, check_key, load_keys, load_results, save_result
from repolens.db import Database
from repolens.settings import ROOT
from scoring import NotJudged, check_judgements, compare, is_near, is_right, write_results

KEYS = load_keys()
OWN = {name: key for name, key in KEYS.items() if not key.commit}  # the test repositories in this project


def texts_of(name):
    return {file.path: file.text for file in run_eval.read_folder(FIXTURES / name) if file.text is not None}


def key(**changes):
    place = {"path": "a.py", "line": 10, "code": "x = 1"}
    values = {
        "name": "one", "about": "", "url": "https://github.com/example/one", "questions": [],
        "bugs": [{"id": "A1", "what": "The secret of A1", "places": [place]}, {"id": "A2", "what": "", "places": [place]}],
    }  # fmt: skip
    return Key.model_validate(values | changes)


def finding(judgement="A1", label="LIKELY", verified=True, start=10, end=10, why="I read it", path="a.py"):
    return Judged(
        id="R1", label=label, verified=verified, kind="bug", severity="high", path=path, start=start, end=end,
        title="t", explanation="e", found_by=["Model review"], second_model="holds: yes", judgement=judgement, why=why,
    )  # fmt: skip


def result(*findings, name="one", **changes):
    values = {
        "name": name, "commit": "c", "date": "2026-12-27", "status": "complete", "problems": [], "code_files": 2,
        "code_lines": 1234, "seconds": 125.0, "calls": 7, "tokens": 45678, "models": {"reviewer": {"kimi": 2}},
        "findings": list(findings), "answers": [],
    }  # fmt: skip
    return Result.model_validate(values | changes)


# The keys


def test_there_are_15_planted_bugs_and_one_clean_repository():
    assert set(OWN) == {folder.name for folder in FIXTURES.iterdir()}
    assert sorted(len(one.bugs) for one in OWN.values()) == [0, 5, 5, 5]
    assert sum(bool(question.files) for one in KEYS.values() for question in one.questions) == 20


@pytest.mark.parametrize("name", OWN)
def test_every_key_fits_its_repository(name):
    check_key(OWN[name], texts_of(name))


def test_a_key_that_does_not_fit_is_noticed():
    texts = {"a.py": "\n" * 9 + "    x = 1\n"}
    check_key(key(), texts)
    for wrong in ({"a.py": "x = 1\n"}, {"a.py": "\n" * 10 + "x = 1"}, {}):
        with pytest.raises(ValueError, match="A1 is not at a.py:10"):
            check_key(key(), wrong)
    with pytest.raises(ValueError, match="no file b.py"):
        check_key(key(questions=[{"question": "Where?", "files": ["b.py"]}]), texts)


@pytest.mark.parametrize("name", OWN)
def test_the_test_repositories_give_no_hints(name):
    text = "\n".join(texts_of(name).values())
    assert not re.search(r"\b(bugs?|planted|fixme|todo|wrong on purpose|mistake|incorrect|vulnerab\w*|injection|xss)\b", text, re.I)


def test_no_bug_is_mentioned_outside_the_answer_keys():
    """The models would otherwise be told what to find. This also keeps the bugs of the real project out of our tests."""
    prompts = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "backend/repolens/llm/prompts").glob("*"))
    folders = ("backend/repolens", "backend/tests", "eval/fixtures", "frontend/src", "scripts")
    files = [path for folder in folders for path in (ROOT / folder).rglob("*") if path.suffix in (".py", ".js", ".jsx", ".md")]
    everything = "\n".join(path.read_text(encoding="utf-8") for path in [*files, *(ROOT / "eval").glob("*.*")])
    for one in KEYS.values():
        for bug in one.bugs:
            assert bug.what not in everything
            for place in bug.places:
                assert len(place.code) < 12 or place.code not in prompts
                assert not one.commit or place.code not in everything


def test_repolens_never_reads_the_answers():
    for path in (ROOT / "backend/repolens").rglob("*.py"):
        assert not re.search(r"eval/|expected/|fixtures", path.read_text(encoding="utf-8")), path


# The scoring


@pytest.mark.parametrize(("start", "end", "near"), [(13, 20, True), (14, 20, False), (1, 7, True), (1, 6, False), (5, 15, True)])
def test_a_finding_matches_within_3_lines(start, end, near):
    assert is_near(finding(start=start, end=end), key().bugs[0]) is near
    assert not is_near(finding(start=start, end=end, path="b.py"), key().bugs[0])


def test_the_second_model_is_scored_on_the_same_findings():
    steps = compare(
        result(
            finding("A1"),
            finding("A1", verified=False),  # the same bug again: right, but found only once
            finding("A2", label="REJECTED", verified=False),  # a real bug that the second model threw away
            finding("wrong", label="REJECTED", verified=False),
            finding("wrong"),
            finding("real", verified=False),
            finding("A2", label="DESIGN NOTE"),  # design notes do not count
        )
    )
    numbers = {step: (one.reported, one.right, one.found) for step, one in steps.items()}
    assert numbers == {"before": (6, 4, {"A1", "A2"}), "after": (4, 3, {"A1"}), "agreed": (2, 1, {"A1"})}


@pytest.mark.parametrize("open_one", [finding(judgement=""), finding(why="")])
def test_nothing_is_scored_before_everything_is_judged(open_one):
    with pytest.raises(NotJudged, match="one R1"):
        write_results({"one": key()}, {"one": result(finding(), open_one)})


def test_a_judgement_must_be_possible():
    check_judgements(key(), result(finding("A1"), finding("real", path="b.py"), finding("wrong", path="b.py")))
    with pytest.raises(ValueError, match="somewhere else"):
        check_judgements(key(), result(finding("A1", path="b.py")))
    with pytest.raises(ValueError, match="unknown judgement 'A9'"):
        check_judgements(key(), result(finding("A9")))


def test_an_answer_is_right_if_it_cites_a_right_file():
    def answer(*cited, answered=True):
        return Answer(question="?", answered=answered, cited=list(cited), model="m")

    known, unknown = Question(question="?", files=["a.py", "b.py"]), Question(question="?", files=[])
    assert is_right(known, answer("b.py", "c.py"))
    assert not is_right(known, answer("c.py"))
    assert not is_right(known, answer(answered=False))
    assert is_right(unknown, answer(answered=False))
    assert not is_right(unknown, answer("a.py"))


def test_the_page_shows_counts_and_names_no_bug():
    questions = [{"question": "Where?", "files": ["a.py"]}, {"question": "Who?", "files": []}]
    answers = [
        {"question": "Where?", "answered": True, "cited": ["a.py"], "model": "m"},
        {"question": "Who?", "answered": True, "cited": ["a.py"], "model": "m"},
    ]
    every_key = {
        "one": key(questions=questions), "clean": key(name="clean", bugs=[]),
        "real": key(name="real", commit="abc"), "later": key(name="later"),
    }  # fmt: skip
    page = write_results(
        every_key,
        {
            "one": result(
                finding("A1"), finding("real"), finding("wrong", label="REJECTED", verified=False),
                finding("A2", label="REJECTED", verified=False), answers=answers,
            ),
            "clean": result(finding("wrong"), name="clean", problems=["vectors: 0 of 3 pieces done."]),
            "real": result(finding("A2", verified=False), name="real"),
        },
    )
    assert "| Test repositories | 2 of 3 (67%), missed | 1 of 2 (50%), missed |" in page
    assert "| real | 1 of 1 (100%), reached | 1 of 2 (50%), missed |" in page  # a bad result must not hide behind a good one
    assert "Chat answers that cite the right file (goal: 85%): 1 of 1 (100%), reached" in page
    assert "| Questions that the code does not answer, and the chat says so | 0 of 1 (0%) |" in page
    assert "| one | 2 files, 1,234 lines | complete | 2 min 05 s | 7 | 45,678 |" in page
    assert "| one | 2 | A1 | A2 | 1 | 0 | 0 |" in page
    assert "| clean | 0 | - | - | 0 | 1 | 0 |" in page
    assert "### Test repositories, 2 planted bugs" in page and "### real, 2 known bugs" in page
    assert "| Reviewer and scanners alone | 5 | 3 of 5 (60%) | 2 of 2 (100%) |" in page
    assert "| After the second model | 1 | 1 of 1 (100%) | 1 of 2 (50%) |" in page
    assert "| Only those the second model agreed with | 0 | none | 0 of 2 (0%) |" in page
    assert "- later: not measured\n- clean: vectors: 0 of 3 pieces done." in page
    assert "The secret of A1" not in page


# The run, with a fake model server


@pytest.fixture
def results_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(eval_keys, "RESULTS", tmp_path / "results")
    return tmp_path / "results"


@pytest.fixture
def models(settings):
    return FakeModels(settings)


@pytest.fixture
def quota(tmp_path):
    return Database(tmp_path / "app.db")


@pytest.fixture
def evaluation(settings, tmp_path, models, quota):
    return run_eval.Evaluation(settings, tmp_path / "run", quota, models.client(), pause=0)


def report_the_fine(user):
    """Report the first return of the file about fines, as a reviewer would."""
    file_id = re.search(r"^=== (F\d+) library/fines\.py", user, re.M)
    if not file_id:
        return '{"findings": []}'
    line = re.search(r"^\d+\| +return 0$", user, re.M)[0]
    found = {
        "file": file_id[1], "quote": [line], "kind": "bug", "severity": "low", "title": "It returns 0",
        "explanation": "It does.", "suggestion": "Do not.",
    }  # fmt: skip
    return json.dumps({"findings": [found]})


def cite_what_is_shown(user):
    """Which code is shown can differ, because most texts are equally close for the fake embeddings."""
    path, line = re.search(r"^=== (\S+).* ===\n(\d+)\| ", user, re.M).groups()
    return f"It says so [{path}:{line}-{line}]."


def test_a_run_records_findings_costs_and_answers(evaluation, models, quota):
    models.review = report_the_fine
    models.verify = lambda user: json.dumps(verdict_on(user, "wrong"))
    models.chat = cite_what_is_shown
    done = evaluation.run(KEYS["library"])

    assert done.status == "complete" and done.problems == []
    assert (done.code_files, done.code_lines > 300) == (7, True)
    assert done.commit == run_eval.fingerprint(run_eval.read_folder(FIXTURES / "library"))
    [found] = done.findings
    assert (found.path, found.label, found.verified, found.judgement) == ("library/fines.py", "REJECTED", False, "")
    assert found.found_by == ["Model review"] and found.second_model == "wrong: With 0 it fails."
    assert done.calls == sum(sum(models.values()) for role, models in done.models.items() if role not in ("chat", "embeddings"))
    assert done.calls > 0 and done.tokens > 0 and done.seconds > 0
    assert len(done.answers) == 4
    assert all(answer.answered and answer.model == "gpt_oss" and len(answer.cited) == 1 for answer in done.answers)
    with quota.connect() as db:
        assert db.execute("SELECT sum(requests) FROM daily_usage").fetchone()[0] >= done.calls
        assert db.execute("SELECT count(*) FROM analyses").fetchone()[0] == 0
    assert "eval" not in models.sent_text() and "fixture" not in models.sent_text()


def test_a_chat_that_cannot_answer_is_recorded_as_not_answered(evaluation, models):
    models.down = {"gpt_oss", "flash_lite"}
    done = evaluation.run(KEYS["snippets"])
    assert [answer.answered for answer in done.answers] == [False] * 3
    assert done.answers[0].model.startswith("none: ")
    assert "chat" not in done.models  # failed requests are no answers


def test_what_did_not_finish_is_recorded(evaluation, models):
    models.summary = lambda user: "I cannot do that."
    done = evaluation.run(KEYS["snippets"])
    assert done.status == "partial"
    [problem] = done.problems
    assert problem.startswith("summary: ")


def test_the_fingerprint_changes_with_the_code():
    files = run_eval.read_folder(FIXTURES / "snippets")
    before = run_eval.fingerprint(files)
    files[0].text += " "
    assert run_eval.fingerprint(files) != before


def test_a_wrong_key_stops_the_run_before_any_quota_is_used(evaluation, models):
    with pytest.raises(ValueError, match="A1 is not at"):
        evaluation.run(key(name="snippets"))
    assert models.requests == []


def test_judged_results_are_never_overwritten(results_folder, monkeypatch, capsys):
    save_result(result(finding(), name="library"))
    assert load_results(["library", "trips"])["library"].findings == [finding()]
    monkeypatch.setattr(run_eval, "Evaluation", None)  # any run would crash
    monkeypatch.setattr("sys.argv", ["run_eval.py", "library"])
    with pytest.raises(SystemExit):
        run_eval.main()
    assert "Delete it first: library" in capsys.readouterr().err


def test_scoring_writes_nothing_until_all_is_judged(results_folder, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_eval, "EVAL", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_eval.py", "--score"])
    save_result(result(finding("", why=""), name="snippets"))
    assert run_eval.main() == 1
    assert "Not judged yet: snippets R1" in capsys.readouterr().out and not (tmp_path / "RESULTS.md").exists()
    save_result(result(name="snippets", answers=[{"question": "?", "answered": False, "cited": [], "model": "m"}] * 3))
    assert run_eval.main() == 0
    assert "- library: not measured" in (tmp_path / "RESULTS.md").read_text(encoding="utf-8")
