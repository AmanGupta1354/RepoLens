"""API tests with a fake download, so they need no network."""

import json
import re
import threading
import time
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from fakes import FakeModels, explain_first_line, sign_up, verdict_on
from repolens.db import Database
from repolens.ingest import git_fetch
from repolens.ingest.git_fetch import IngestError, SourceFile
from repolens.main import create_app
from repolens.pipeline import graph
from repolens.review import scanners, workspace

URL = "https://github.com/someone/project"
FILES = [
    SourceFile("app/main.py", 60, "from app.tools import add\n\ndef main():\n    return add(1)\n"),
    SourceFile("app/tools.py", 30, "def add(x):\n    return x + 1\n"),
    SourceFile("README.md", 5, "# Hi\n"),
    SourceFile("logo.png", 900, None, "binary or image"),
]

TOOLS = (FILES[1].path, FILES[1].text)


@pytest.fixture
def database(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def models(settings):
    return FakeModels(settings)


@pytest.fixture
def client(database, settings, models, monkeypatch):
    monkeypatch.setattr(git_fetch, "latest_commit", lambda url: "a" * 40)
    monkeypatch.setattr(graph, "download", lambda url, sha: FILES)
    monkeypatch.setattr(settings.config.accounts, "analyses_per_day", 20)  # the limits have their own tests
    with TestClient(create_app(database, settings, models.client())) as client:
        sign_up(client)
        yield client


def analyse(client):
    analysis_id = client.post("/api/analyses", json={"url": URL}).json()["id"]
    return analysis_id, wait(client, analysis_id)


def stages(body):
    return {s["name"]: s["status"] for s in body["stages"]}


def detail(body, stage):
    return next(s["detail"] for s in body["stages"] if s["name"] == stage)


def wait(client, analysis_id):
    for _ in range(500):
        body = client.get(f"/api/analyses/{analysis_id}").json()
        if body["status"] not in ("queued", "running"):
            return body
        time.sleep(0.02)
    raise AssertionError("the analysis did not finish")


def test_analysis_runs_to_the_end(client):
    started = client.post("/api/analyses", json={"url": URL})
    assert (started.status_code, started.json()["reused"]) == (201, False)
    body = wait(client, started.json()["id"])
    assert (body["status"], body["owner"], body["commit_sha"]) == ("complete", "someone", "a" * 40)
    assert stages(body) == dict.fromkeys(graph.STAGES, "done")
    assert body["stages"][0]["detail"] == "3 files read, 1 skipped"
    files = {f["path"]: f for f in body["files"]}
    assert files["app/main.py"]["file_id"] in ("F1", "F2")
    assert files["logo.png"]["skip_reason"] == "binary or image"
    assert "text" not in files["app/main.py"]


def test_same_commit_is_not_analysed_twice(client):
    first = client.post("/api/analyses", json={"url": URL}).json()
    wait(client, first["id"])
    again = client.post("/api/analyses", json={"url": URL + "/"})
    assert (again.status_code, again.json()) == (200, {"id": first["id"], "reused": True})


def test_file_text_comes_with_symbols(client):
    analysis_id = client.post("/api/analyses", json={"url": URL}).json()["id"]
    wait(client, analysis_id)
    file = client.get(f"/api/analyses/{analysis_id}/files/app/tools.py").json()
    assert file["text"] == FILES[1].text
    assert [(s["qualname"], s["start_line"], s["end_line"]) for s in file["symbols"]] == [("add", 1, 2)]


@pytest.mark.parametrize("path", ["missing.py", "../../.env", "..%2F..%2F.env", "C:/Windows/win.ini"])
def test_only_analysed_files_can_be_read(client, path):
    analysis_id = client.post("/api/analyses", json={"url": URL}).json()["id"]
    wait(client, analysis_id)
    assert client.get(f"/api/analyses/{analysis_id}/files/{path}").status_code == 404


def test_events_end_with_the_final_status(client):
    analysis_id = client.post("/api/analyses", json={"url": URL}).json()["id"]
    response = client.get(f"/api/analyses/{analysis_id}/events")
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["status"] == "complete"
    assert all(stage["status"] == "done" for stage in events[-1]["stages"])


def test_bad_urls_and_missing_repos_are_explained(client, monkeypatch):
    bad = client.post("/api/analyses", json={"url": "https://gitlab.com/a/b"})
    assert bad.status_code == 422 and "github.com/owner/repo" in bad.json()["detail"]

    def missing(url):
        raise IngestError("Repository not found, or it is private.")

    monkeypatch.setattr(git_fetch, "latest_commit", missing)
    response = client.post("/api/analyses", json={"url": URL})
    assert (response.status_code, response.json()["detail"]) == (400, "Repository not found, or it is private.")
    assert client.get("/api/analyses/nope").status_code == 404
    assert client.get("/api/analyses/nope/events").status_code == 404


def test_failures_are_reported_and_can_be_retried(client, monkeypatch):
    def too_big(url, sha):
        raise IngestError("This repository is larger than the 100 MB limit.")

    monkeypatch.setattr(graph, "download", too_big)
    first = client.post("/api/analyses", json={"url": URL}).json()["id"]
    body = wait(client, first)
    assert (body["status"], body["error"]) == ("failed", "This repository is larger than the 100 MB limit.")
    assert body["stages"][0]["status"] == "failed"

    monkeypatch.setattr(graph, "download", lambda url, sha: FILES)
    second = client.post("/api/analyses", json={"url": URL}).json()
    assert second["reused"] is False and wait(client, second["id"])["status"] == "complete"


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def crash(url, sha):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(graph, "download", crash)
    body = wait(client, client.post("/api/analyses", json={"url": URL}).json()["id"])
    assert body["status"] == "failed" and "secret detail" not in json.dumps(body)


def test_overview_and_notes_are_returned(client):
    _, body = analyse(client)
    assert [s["text"] for s in body["summary"]["overview"]] == ["Sentence 1.", "Sentence 2.", "Sentence 3."]
    source = body["summary"]["overview"][0]["sources"][0]
    assert source["path"] in ("app/main.py", "app/tools.py") and (source["start"], source["end"]) == (1, 2)
    notes = {f["path"]: f["note"] for f in body["files"]}
    assert notes["app/main.py"].startswith("Note for F") and notes["logo.png"] is None
    # Notes, plan, one chapter, story, facts, diagram and two for the review. Embeddings are counted apart.
    assert body["usage"]["calls"] == 8


def test_the_explanation_is_returned_with_its_sources(client):
    analysis_id, body = analyse(client)
    [topic] = body["explanation"]["topics"]
    assert (topic["name"], topic["question"]) == ("Adding numbers", "How is one added?") and topic["in_short"]["text"] == "It starts here."
    assert sorted(topic["files"]) == ["app/main.py", "app/tools.py"]
    [source] = topic["sections"][0]["paragraphs"][0]["sources"]
    assert (source["start"], source["end"]) == (1, 1) and source["path"] in topic["files"]
    assert body["explanation"]["missing"] == [] and detail(body, "explanation") == "1 paragraph in 1 chapter"


def test_without_a_plan_the_folders_are_explained(client, models):
    models.outline = lambda user: httpx.Response(400, json={"error": {"message": "DEGRADED"}})
    _, body = analyse(client)
    assert stages(body)["explanation"] == "done" and [t["name"] for t in body["explanation"]["topics"]] == ["app"]


def test_the_summary_is_written_from_the_chapters(client, models):
    analyse(client)
    users = [body["messages"][1]["content"] for _, body in models.requests if "messages" in body]
    [story] = [user for user in users if "Finished chapters" in user]
    assert re.search(r"# Adding numbers\nIt starts here. \[F\d:1-1\]\n## How it works", story)


def test_without_an_explanation_there_is_still_a_summary(client, models):
    models.explanation = lambda user: httpx.Response(400, json={"error": {"message": "DEGRADED"}})
    _, body = analyse(client)
    assert (stages(body)["explanation"], stages(body)["summary"]) == ("failed", "done") and body["summary"]["problem"]


def test_a_summary_without_its_technical_part_is_partial(client, models):
    models.summary = lambda user: "not json"
    _, body = analyse(client)
    assert (body["status"], stages(body)["summary"]) == ("partial", "partial")
    assert "The technical part is missing." in detail(body, "summary") and body["summary"]["overview"] and not body["summary"]["stack"]


def test_an_explanation_that_is_all_invented_is_not_shown(client, models):
    models.explanation = lambda user: json.dumps(explain_first_line(user, "`made_up_name` does it."))
    _, body = analyse(client)
    assert (body["status"], stages(body)["explanation"], stages(body)["review"]) == ("partial", "failed", "done")
    assert body["explanation"] is None
    assert "Dropped 2 that did not match the code. Some chapters have no text" in detail(body, "explanation")


def test_the_diagram_is_returned_with_its_evidence(client):
    analysis_id, body = analyse(client)
    diagram = body["architecture"]
    assert diagram["mermaid"].startswith("flowchart TB\n")
    assert {node["path"] for node in diagram["nodes"]} == {"app/main.py", "app/tools.py"}
    place = diagram["arrows"][0]["evidence"][0]
    assert (place["src"], place["dst"], place["kind"]) == ("app/main.py", "app/tools.py", "call")
    source = client.get(f"/api/analyses/{analysis_id}/files/{place['src']}").json()["text"].split("\n")
    assert "add(1)" in source[place["line"] - 1]  # the evidence really is on that line


def test_a_diagram_without_evidence_is_not_shown(client, models):
    invented = {"source": "F1", "target": "F77", "label": "x"}
    part = {"file": "F1", "label": "x", "group": "y"}
    models.architecture = lambda user: json.dumps({"components": [part, part], "connections": [invented]})
    _, body = analyse(client)
    assert (body["status"], stages(body)["architecture"], stages(body)["summary"]) == ("partial", "failed", "done")
    assert body["architecture"] is None
    assert "None of the arrows" in detail(body, "architecture")  # the real reason, not a general error


def test_nothing_to_draw_is_not_a_failure(client, models, monkeypatch):
    monkeypatch.setattr(graph, "download", lambda url, sha: FILES[1:])  # one code file, so no links
    _, body = analyse(client)
    assert body["status"] == "complete" and body["architecture"] is None
    assert "nothing to draw" in detail(body, "architecture")


def test_without_ai_models_the_files_still_work_and_the_result_is_partial(client, models):
    models.down = {"kimi", "glm", "nemotron", "nemotron_fast", "flash_lite", "nemotron_embed", "gemini_embed"}
    analysis_id, body = analyse(client)
    assert body["status"] == "partial" and body["summary"] is None
    assert stages(body) == {
        "download": "done", "secrets": "done", "parse": "done", "map": "done", "index": "done", "scan": "done",
        "vectors": "failed", "notes": "failed", "summary": "failed", "architecture": "failed",
        "explanation": "failed", "review": "failed", "verify": "done",  # there was nothing to check
    }  # fmt: skip
    assert client.get(f"/api/analyses/{analysis_id}/files/app/main.py").status_code == 200
    # gpt_oss still answers, and word search is enough to find the code.
    answer = client.post(f"/api/analyses/{analysis_id}/chat", json={"question": "What does add do?"})
    assert answer.json()["answered"] is True


def test_a_partial_result_is_tried_again_and_reuses_saved_answers(client, models):
    models.down = {"kimi", "glm", "nemotron_fast"}
    models.summary = lambda user: "not json"
    first, body = analyse(client)
    assert body["status"] == "partial" and stages(body)["notes"] == "done"
    models.summary, models.requests = FakeModels(client.app.state.router.settings).summary, []
    second, body = analyse(client)
    assert second != first and body["status"] == "complete"
    asked = [body["messages"][0]["content"] for _, body in models.requests]  # fails if an embedding was sent again
    assert asked and all("technical overview" in system for system in asked)


def test_when_the_call_budget_runs_out_the_result_is_partial(client, monkeypatch):
    monkeypatch.setattr(client.app.state.jobs.config.budget, "max_calls", 1)
    _, body = analyse(client)
    assert (body["status"], stages(body)["notes"], stages(body)["summary"]) == ("partial", "done", "failed")
    assert "limit of 1 model calls" in detail(body, "review")


def problem(**changes):
    found = {
        "file": "F1", "quote": [], "kind": "bug", "severity": "high",
        "title": "It goes wrong", "explanation": "With 0 it fails.", "suggestion": "Check it.",
    }  # fmt: skip
    return found | changes


def answer_about(path, *problems):
    """A review that gives the file the ID that the request gave it."""

    def answer(user):
        file_id = re.search(rf"=== (F\d+) {re.escape(path)}", user)[1]
        return json.dumps({"findings": [found | {"file": file_id} for found in problems]})

    return answer


def test_a_finding_needs_the_exact_text_of_its_lines(client, models):
    real = problem(quote=["2|     return x + 1"])
    models.review = answer_about("app/tools.py", real, real | {"quote": ["2|     return x + 2"]}, problem(quote=["1|     return x + 1"]))
    _, body = analyse(client)
    [finding] = body["review"]["findings"]
    assert (finding["path"], finding["start"], finding["quote"]) == ("app/tools.py", 2, "    return x + 1")
    assert (finding["label"], finding["verified"], finding["model"]) == ("LIKELY", True, "flash_lite_deep")
    assert set(body["review"]["reviewed"]) == {"app/main.py", "app/tools.py"} and not body["review"]["not_reviewed"]
    assert body["status"] == "complete" and "Dropped 4" in detail(body, "review")  # two in each of the two passes


def test_a_second_model_can_reject_a_finding(client, models):
    models.review = answer_about("app/tools.py", problem(quote=["2|     return x + 1"]), problem(quote=["1| def add(x):"], kind="design"))
    models.verify = lambda user: json.dumps(verdict_on(user, "wrong"))
    _, body = analyse(client)
    labels = {finding["label"]: finding["check"] for finding in body["review"]["findings"]}
    assert set(labels) == {"REJECTED", "DESIGN NOTE"} and body["status"] == "complete"
    assert (labels["REJECTED"]["reason"], labels["REJECTED"]["model"]) == ("With 0 it fails.", "nemotron-3.5-super-vl-120b-a12b")
    assert detail(body, "verify") == "1 of 1 finding checked by a second model, 1 rejected"


def test_without_a_second_model_findings_stay_not_verified(client, models):
    models.review = answer_about("app/tools.py", problem(quote=["2|     return x + 1"]))
    models.verify = lambda user: "not json"
    _, body = analyse(client)
    [finding] = body["review"]["findings"]
    assert (finding["label"], finding["verified"], finding["check"]["reason"]) == ("LIKELY", False, "no other model answered")
    assert (body["status"], stages(body)["review"], stages(body)["verify"]) == ("partial", "done", "failed")


def test_missing_scanners_are_named_but_do_not_make_the_result_partial(client):
    _, body = analyse(client)
    scanners = {s["name"]: (s["status"], s["detail"]) for s in body["review"]["scanners"]}
    assert set(scanners) == {"Gitleaks", "Ruff", "Bandit", "Semgrep"} and body["status"] == "complete"
    assert all(status == "skipped" and "not installed" in reason for status, reason in scanners.values())


def test_installing_a_scanner_leads_to_a_new_analysis(client, monkeypatch):
    first, _ = analyse(client)
    assert analyse(client)[0] == first and client.get("/api/health").json()["scanners"] == []
    monkeypatch.setattr(workspace, "find_tool", lambda name: "/tools/ruff" if name == "ruff" else None)
    assert client.get("/api/health").json()["scanners"] == ["ruff"]
    assert analyse(client)[0] != first


def test_a_failed_review_keeps_the_scanner_reports(client, models, monkeypatch):
    found = scanners.to_finding("Ruff", scanners.Hit("f0.py", 2, 2, "F821", "Undefined name", "medium", "bug"), *TOOLS)
    reports = [scanners.ScannerReport("Ruff", "done", "1 report"), scanners.ScannerReport("Bandit", "failed", "it crashed")]
    monkeypatch.setattr(graph, "run_scanners", lambda texts: ([found], reports))
    models.review = lambda user: "not json"
    _, body = analyse(client)
    assert (body["status"], stages(body)["scan"], stages(body)["review"]) == ("partial", "partial", "failed")
    [finding] = body["review"]["findings"]
    assert finding["sources"] == [{"by": "Ruff F821", "title": "Undefined name"}] and finding["quote"] == "    return x + 1"
    assert set(body["review"]["not_reviewed"]) == {"app/main.py", "app/tools.py"}


def test_a_crash_in_an_optional_stage_keeps_the_other_results(client, monkeypatch):
    def crash(*args):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(graph, "index_meaning", crash)
    _, body = analyse(client)
    assert (body["status"], stages(body)["vectors"], stages(body)["summary"]) == ("partial", "failed", "done")
    assert body["summary"] and "secret detail" not in json.dumps(body)


def test_chat_answers_with_real_lines_and_remembers(client):
    analysis_id, _ = analyse(client)
    url = f"/api/analyses/{analysis_id}/chat"
    response = client.post(url, json={"question": "What does add do?"})
    assert response.status_code == 201
    assert response.json()["answer"] == "It adds one \u27e61\u27e7."
    assert response.json()["citations"] == [{"path": "app/tools.py", "start": 1, "end": 2}]
    assert client.get(url).json() == [response.json()]


def test_chat_needs_a_question_and_a_searchable_repo(client, monkeypatch):
    analysis_id, _ = analyse(client)
    url = f"/api/analyses/{analysis_id}/chat"
    assert client.post(url, json={"question": "   "}).status_code == 422
    assert client.post(url, json={"question": "x" * 1001}).status_code == 422
    assert client.post("/api/analyses/nope/chat", json={"question": "hi"}).status_code == 404
    client.app.state.db.create_analysis("early", "a", "b", "c" * 40, "hash", graph.STAGES)
    assert client.post("/api/analyses/early/chat", json={"question": "hi"}).status_code == 409


def test_chat_says_so_when_no_model_answers(client, models):
    analysis_id, _ = analyse(client)
    models.down = {"gpt_oss", "flash_lite"}
    response = client.post(f"/api/analyses/{analysis_id}/chat", json={"question": "What does add do?"})
    assert response.status_code == 503 and "No chat model" in response.json()["detail"]
    assert client.get(f"/api/analyses/{analysis_id}/chat").json() == []


def test_keys_in_the_repo_never_reach_a_model(client, models, monkeypatch):
    secret = "AKIA" + "ABCDEFGHIJKLMNOP"
    leaky = [SourceFile("app/tools.py", 60, f'def add(x):\n    key = "{secret}"\n    return x\n')]
    leaky.append(SourceFile("README.md", 40, f"# Hi\nUse {secret}\n"))
    monkeypatch.setattr(graph, "download", lambda url, sha: leaky)
    analysis_id, _ = analyse(client)
    client.post(f"/api/analyses/{analysis_id}/chat", json={"question": "What does add do?"})
    roles = {name for name, _ in models.requests}
    assert {"flash_lite", "nemotron", "nemotron_embed", "gpt_oss"} <= roles  # notes, summary, search and chat all ran
    assert secret not in models.sent_text() and "[hidden secret]" in models.sent_text()
    body = client.get(f"/api/analyses/{analysis_id}").json()
    leaks = {(f["path"], f["start"], f["quote"]) for f in body["review"]["findings"] if "secret" in f["title"]}
    assert leaks == {("app/tools.py", 2, '    key = "[hidden secret]"'), ("README.md", 2, "Use [hidden secret]")}
    database = client.app.state.db.path  # the search index and the saved answers are in there too
    stored = b"".join(file.read_bytes() for file in database.parent.glob(database.name + "*"))
    assert secret.encode() not in stored and b"[hidden secret]" in stored


def test_a_restart_marks_lost_jobs_as_interrupted(database, settings):
    db = Database(database)
    db.create_analysis("lost", "a", "b", "c" * 40, "hash", ["download"])
    db.set_status("lost", "running")
    db.start_stage("lost", "download")
    db.create_analysis("waiting", "a", "c", "d" * 40, "hash", ["download"])  # it had not started yet
    with TestClient(create_app(database, settings)) as client:
        sign_up(client)
        body = client.get("/api/analyses/lost").json()
        waiting = client.get("/api/analyses/waiting").json()
    assert body["status"] == "interrupted" and body["stages"][0]["status"] == "failed"
    assert waiting["status"] == "interrupted"


# --- cancel ---


@pytest.fixture
def held(monkeypatch):
    """Stops an analysis inside one function of the pipeline, until the test lets it go on."""

    def hold(name):
        original, reached, go_on = getattr(graph, name), threading.Event(), threading.Event()

        def waiting(*args, **kwargs):
            reached.set()
            assert go_on.wait(10)
            return original(*args, **kwargs)

        monkeypatch.setattr(graph, name, waiting)
        return reached, go_on

    return hold


def idle(client):
    """Wait until the worker thread has really stopped."""
    for _ in range(500):
        if not client.app.state.jobs.tasks:
            return
        time.sleep(0.02)
    raise AssertionError("the analysis did not stop")


@pytest.mark.parametrize(("function", "stage"), [("download", "download"), ("plan_chapters", "explanation")])
def test_a_running_analysis_can_be_cancelled(client, held, models, function, stage):
    reached, go_on = held(function)
    analysis_id = client.post("/api/analyses", json={"url": URL}).json()["id"]
    assert reached.wait(10)
    assert client.post(f"/api/analyses/{analysis_id}/cancel").json() == {"status": "cancelled"}
    before = client.get(f"/api/analyses/{analysis_id}").json()  # at once, although its thread has not stopped yet
    calls = len(models.requests)
    go_on.set()
    idle(client)
    after = client.get(f"/api/analyses/{analysis_id}").json()
    for body in (before, after):
        assert (body["status"], body["error"]) == ("cancelled", "You cancelled this analysis.")
        assert stages(body)[stage] == "failed" and stages(body)["review"] == "waiting"
    assert after["explanation"] is None and stages(after)["summary"] == "waiting"  # no later stage started
    assert {name for name, _ in models.requests[calls:]} <= {"nemotron_embed"}  # that request was already on its way

    again = client.post("/api/analyses", json={"url": URL}).json()
    assert again["reused"] is False and wait(client, again["id"])["status"] == "complete"


def test_a_waiting_analysis_can_be_cancelled(client, held):
    reached, go_on = held("download")
    first = client.post("/api/analyses", json={"url": URL}).json()["id"]
    assert reached.wait(10)
    second = client.post("/api/analyses", json={"url": URL + "2"}).json()["id"]
    assert client.post(f"/api/analyses/{second}/cancel").json() == {"status": "cancelled"}
    go_on.set()
    assert wait(client, first)["status"] == "complete"
    idle(client)
    body = client.get(f"/api/analyses/{second}").json()
    assert body["status"] == "cancelled" and set(stages(body).values()) == {"waiting"}


def test_a_finished_analysis_cannot_be_cancelled(client):
    analysis_id, _ = analyse(client)
    assert client.post(f"/api/analyses/{analysis_id}/cancel").json() == {"status": "complete"}
    assert client.get(f"/api/analyses/{analysis_id}").json()["status"] == "complete"
    assert client.post("/api/analyses/nope/cancel").status_code == 404


def test_other_host_names_are_refused(client):
    assert client.get("/api/health", headers={"host": "evil.com"}).status_code == 400


def test_the_report_can_be_downloaded(client, models):
    models.review = answer_about("app/tools.py", problem(quote=["2|     return x + 1"]))
    analysis_id, _ = analyse(client)
    response = client.get(f"/api/analyses/{analysis_id}/report.pdf")
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'attachment; filename="someone-project-aaaaaaa.pdf"'
    assert response.headers["x-content-type-options"] == "nosniff"
    text = "".join(page.extract_text() for page in PdfReader(BytesIO(response.content)).pages)
    for part in ("RepoLens report", "Architecture", "Likely problems (1)", "return x + 1"):
        assert part in text


def test_only_a_finished_analysis_has_a_report(client, monkeypatch):
    assert client.get("/api/analyses/nope/report.pdf").status_code == 404

    def broken(url, sha):
        raise IngestError("Too big.")

    monkeypatch.setattr(graph, "download", broken)
    analysis_id, body = analyse(client)
    assert body["status"] == "failed"
    assert client.get(f"/api/analyses/{analysis_id}/report.pdf").status_code == 409
