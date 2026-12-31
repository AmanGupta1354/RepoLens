"""The page as the Docker image serves it, and what may get into that image."""

import pytest
from fastapi.testclient import TestClient

from repolens.api.page import Page
from repolens.main import create_app
from repolens.settings import ROOT


@pytest.fixture
def client(tmp_path, settings):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>RepoLens</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("run()", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    app = create_app(tmp_path / "test.db", settings)
    app.mount("/", Page(dist))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("address", ["/", "/report/abc", "/sign-in", "/analyzing/abc?tab=files"])
def test_every_address_of_the_page_opens_it(client, address):
    answer = client.get(address)
    assert (answer.status_code, answer.text) == (200, "<title>RepoLens</title>")
    assert answer.headers["cache-control"] == "no-cache"


def test_files_and_the_api_keep_their_own_answers(client):
    script = client.get("/assets/app.js")
    assert script.text == "run()" and "javascript" in script.headers["content-type"]
    assert client.get("/assets/old.js").status_code == 404  # not the page, which would be a confusing script error
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/api/analyses/abc").status_code == 401


@pytest.mark.parametrize("address", ["/../secret.txt", "/..%2Fsecret.txt", "/assets/..%2F..%2Fsecret.txt", "/%2e%2e/secret.txt"])
def test_nothing_outside_the_page_can_be_read(client, address):
    assert "not for the web" not in client.get(address).text


def test_the_image_gets_only_what_is_listed():
    lines = [line for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    assert lines[0] == "*"  # everything is left out, and then a few things are let in
    allowed = {line[1:] for line in lines if line.startswith("!")}
    assert allowed == {
        "backend/repolens", "backend/requirements.txt", "backend/requirements-tools.txt",
        "frontend", "config.yaml", "THIRD_PARTY_NOTICES.md",
    }  # fmt: skip
