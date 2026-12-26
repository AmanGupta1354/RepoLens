"""API tests with a fake download, so they need no network."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from repolens.db import Database
from repolens.ingest import git_fetch
from repolens.ingest.git_fetch import IngestError, SourceFile
from repolens.main import create_app
from repolens.pipeline import graph

URL = "https://github.com/someone/project"
FILES = [
    SourceFile("app/main.py", 60, "from app.tools import add\n\ndef main():\n    return add(1)\n"),
    SourceFile("app/tools.py", 30, "def add(x):\n    return x + 1\n"),
    SourceFile("README.md", 5, "# Hi\n"),
    SourceFile("logo.png", 900, None, "binary or image"),
]


@pytest.fixture
def database(tmp_path):
    return tmp_path / "test.db"


@pytest.fixture
def client(database, monkeypatch):
    monkeypatch.setattr(git_fetch, "latest_commit", lambda url: "a" * 40)
    monkeypatch.setattr(graph, "download", lambda url, sha: FILES)
    with TestClient(create_app(database)) as client:
        yield client


def wait(client, analysis_id):
    for _ in range(200):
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
    assert [(s["name"], s["status"]) for s in body["stages"]] == [("download", "done"), ("parse", "done"), ("map", "done")]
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


def test_a_restart_marks_lost_jobs_as_interrupted(database):
    db = Database(database)
    db.create_analysis("lost", "a", "b", "c" * 40, "hash", ["download"])
    db.set_status("lost", "running")
    db.start_stage("lost", "download")
    with TestClient(create_app(database)) as client:
        body = client.get("/api/analyses/lost").json()
    assert body["status"] == "interrupted" and body["stages"][0]["status"] == "failed"


def test_other_host_names_are_refused(client):
    assert client.get("/api/health", headers={"host": "evil.com"}).status_code == 400
