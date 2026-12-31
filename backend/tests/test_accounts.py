"""Accounts, sessions and daily limits, tried through the API as a browser would."""

import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from fakes import FakeModels, sign_up
from repolens.accounts import accounts, limits
from repolens.accounts.accounts import Attempts
from repolens.accounts.passwords import CODE_LETTERS, hash_code, hash_password, is_password, new_recovery_code
from repolens.api import analyses
from repolens.api.accounts import COOKIE
from repolens.db import Database
from repolens.ingest import git_fetch
from repolens.ingest.git_fetch import IngestError, SourceFile
from repolens.main import create_app
from repolens.pipeline import graph
from repolens.settings import ROOT

EMAIL, PASSWORD = "someone@example.com", "a good password"
FILES = [SourceFile("app/main.py", 30, "def add(x):\n    return x + 1\n")]


@pytest.fixture
def app(tmp_path, settings, monkeypatch):
    monkeypatch.setattr(git_fetch, "latest_commit", lambda url: url.encode().hex()[-40:])  # every repository has its own
    monkeypatch.setattr(graph, "download", lambda url, sha: FILES)
    return create_app(tmp_path / "test.db", settings, FakeModels(settings).client())


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def other(client, app):
    """A second browser on the same server."""
    return TestClient(app)


def sign_in(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/account/sign-in", json={"email": email, "password": password})


def start(client, name="project"):
    return client.post("/api/analyses", json={"url": f"https://github.com/someone/{name}"})


def finish(client, analysis_id):
    client.get(f"/api/analyses/{analysis_id}/events")  # the stream ends together with the analysis
    return client.get(f"/api/analyses/{analysis_id}").json()["status"]


def ask(client, analysis_id, question="What does add do?"):
    return client.post(f"/api/analyses/{analysis_id}/chat", json={"question": question})


# --- who may do what ---

PUBLIC = {
    ("get", "/api/health"), ("get", "/api/account"), ("post", "/api/account"), ("post", "/api/account/sign-in"),
    ("post", "/api/account/sign-out"), ("post", "/api/account/new-password"),
}  # fmt: skip


def test_every_other_address_needs_an_account(client, app):
    routes = {(method, path) for path, methods in app.openapi()["paths"].items() for method in methods}
    assert routes > PUBLIC and len(routes - PUBLIC) >= 9
    for method, path in routes - PUBLIC:
        answer = client.request(method, path.format(analysis_id="x", path="y"), json={"url": "u", "question": "q"} if method == "post" else None)
        assert (answer.status_code, answer.json()["detail"]) == (401, "Sign in to continue."), (method, path)


def test_sign_up_sign_out_and_sign_in(client):
    assert client.get("/api/account").json() is None
    made = sign_up(client, "  Someone@Example.com ")
    assert (made["email"], made["analyses"], made["questions"]) == (EMAIL, {"used": 0, "limit": 3}, {"used": 0, "limit": 30})
    assert client.get("/api/account").json() == made | {"recovery_code": None}  # the code is shown only once

    token = client.cookies[COOKIE]
    assert client.post("/api/account/sign-out").status_code == 204
    assert client.get("/api/account").json() is None
    client.cookies.set(COOKIE, token, path="/api")
    assert client.get("/api/account").json() is None  # an old copy of the cookie is worth nothing
    assert client.post("/api/account/sign-out").status_code == 204  # twice is no error

    assert sign_in(client, "SOMEONE@example.com").json()["email"] == EMAIL
    assert client.get("/api/account/reports").json() == []


def test_the_cookie_is_closed_to_scripts_and_other_websites(client, app):
    cookie = client.post("/api/account", json={"email": EMAIL, "password": PASSWORD}).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie and "secure" not in cookie
    secure = TestClient(app, base_url="https://localhost")
    assert "; secure" in sign_in(secure).headers["set-cookie"].lower()


def test_a_session_ends_after_30_days(client, monkeypatch):
    sign_up(client)
    monkeypatch.setattr(accounts, "now", lambda: "2999-01-01T00:00:00.000+00:00")
    assert client.get("/api/account").json() is None


@pytest.mark.parametrize(("email", "password", "reason"), [
    ("someone", PASSWORD, "email address like"),
    ("a b@example.com", PASSWORD, "email address like"),
    (EMAIL, "1234567", "at least 8 characters"),
    (EMAIL, EMAIL.upper(), "must not be your email"),
])  # fmt: skip
def test_a_bad_email_or_password_is_explained(client, email, password, reason):
    answer = client.post("/api/account", json={"email": email, "password": password})
    assert answer.status_code == 422 and reason in answer.json()["detail"]
    assert client.get("/api/account").json() is None


def test_an_email_has_one_account(client, other):
    sign_up(client)
    answer = other.post("/api/account", json={"email": "SOMEONE@example.com", "password": "another password"})
    assert answer.status_code == 422 and "already has an account" in answer.json()["detail"]
    assert sign_in(other).status_code == 200  # the first password still works


def test_a_wrong_password_and_an_unknown_email_look_the_same(client, other):
    sign_up(client)
    wrong, unknown = sign_in(other, password="wrong password"), sign_in(other, "nobody@example.com")
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json()) == (
        422, {"detail": "The email address or the password is wrong."})  # fmt: skip


# --- passwords ---


def test_the_database_holds_no_password_code_or_token(client):
    made = sign_up(client)
    path = client.app.state.db.path
    stored = b"".join(file.read_bytes() for file in path.parent.glob(path.name + "*"))
    assert EMAIL.encode() in stored
    for secret in (PASSWORD, made["recovery_code"], made["recovery_code"].replace("-", ""), client.cookies[COOKIE]):
        assert secret.encode() not in stored


def test_hashes():
    assert hash_password("same") != hash_password("same")  # each has its own salt
    assert is_password("same", hash_password("same")) and not is_password("Same", hash_password("same"))
    code = new_recovery_code()
    assert len(code) == 19 and set(code) <= {*CODE_LETTERS, "-"} and code != new_recovery_code()
    assert hash_code(code) == hash_code(f" {code.lower().replace('-', ' ')} ") != hash_code(new_recovery_code())


def test_a_forgotten_password_is_replaced_with_the_recovery_code(client, other):
    code = sign_up(client)["recovery_code"]

    def reset(code, password="a new password", email=EMAIL):
        return other.post("/api/account/new-password", json={"email": email, "recovery_code": code, "password": password})

    assert reset("AAAA-AAAA-AAAA-AAAA").status_code == reset(code, email="nobody@example.com").status_code == 422
    assert "at least 8" in reset(code, "short").json()["detail"]
    changed = reset(code.lower())
    assert changed.status_code == 200 and changed.json()["recovery_code"] not in (None, code)
    assert other.get("/api/account").json()["email"] == EMAIL
    assert client.get("/api/account").json() is None  # the other devices are signed out
    assert reset(code).status_code == 422  # a code works once
    assert sign_in(client).status_code == 422 and sign_in(client, password="a new password").status_code == 200


def test_guessing_is_stopped(client, other):
    code = sign_up(client)["recovery_code"]
    assert [sign_in(other, password="wrong password").status_code for _ in range(6)] == [422] * 5 + [429]
    assert sign_in(other).status_code == 429  # now even the right one has to wait
    body = {"email": EMAIL, "recovery_code": code, "password": "a new password"}
    assert other.post("/api/account/new-password", json=body).status_code == 429
    assert sign_in(other, "nobody@example.com").status_code == 422  # other people are not affected
    assert client.get("/api/account").json()["email"] == EMAIL  # and who is signed in stays signed in


def test_attempts_are_forgotten():
    time = [0.0]
    attempts = Attempts(lambda: time[0])
    assert [attempts.begin("A@x.y") for _ in range(6)] == [True] * 5 + [False]
    time[0] = Attempts.SECONDS + 1
    assert attempts.begin("a@x.y ") and list(attempts.times) == ["a@x.y"]
    attempts.succeeded("a@x.y")
    assert attempts.times == {}


# --- limits ---


def test_new_analyses_are_limited_and_existing_ones_are_free(client, other, settings):
    sign_up(client)
    ids = [start(client, name).json()["id"] for name in ("one", "two", "three")]
    assert [finish(client, one) for one in ids] == ["complete"] * 3
    refused = start(client, "four")
    assert refused.status_code == 429 and refused.json()["detail"].startswith("You have used your 3 new analyses for today.")
    assert start(client, "one").json() == {"id": ids[0], "reused": True}
    assert client.get("/api/account").json()["analyses"] == {"used": 3, "limit": 3}

    sign_up(other, "other@example.com")  # everybody has their own limit
    assert start(other, "one").json() == {"id": ids[0], "reused": True}
    assert other.get("/api/account").json()["analyses"] == {"used": 0, "limit": 3}
    assert start(other, "four").status_code == 201
    assert [one["name"] for one in other.get("/api/account/reports").json()] == ["four", "one"]
    assert sorted(one["name"] for one in client.get("/api/account/reports").json()) == ["one", "three", "two"]


def test_the_limit_starts_again_the_next_day(client, settings, monkeypatch):
    monkeypatch.setattr(settings.config.accounts, "analyses_per_day", 1)
    monkeypatch.setattr(settings.config.accounts, "questions_per_day", 1)
    sign_up(client)
    analysis_id = start(client, "one").json()["id"]
    finish(client, analysis_id)
    assert (ask(client, analysis_id).status_code, ask(client, analysis_id).status_code) == (201, 429)
    assert start(client, "two").status_code == 429
    tomorrow = client.get("/api/account").json()["resets_at"]
    monkeypatch.setattr(limits, "today", lambda: tomorrow[:10])
    assert client.get("/api/account").json()["analyses"]["used"] == 0
    assert ask(client, analysis_id).status_code == 201


def test_an_analysis_that_broke_does_not_count(client, monkeypatch):
    def broken(url, sha):
        raise IngestError("This repository is too large.")

    monkeypatch.setattr(graph, "download", broken)
    sign_up(client)
    assert finish(client, start(client).json()["id"]) == "failed"
    assert client.get("/api/account").json()["analyses"]["used"] == 0


def test_only_who_started_an_analysis_can_cancel_it(client, other):
    sign_up(client)
    sign_up(other, "other@example.com")
    db = client.app.state.db
    db.create_analysis("held", "a", "b", "c" * 40, "hash", ["download"])  # it waits forever
    limits.add_report(db, accounts.find(db, EMAIL)["id"], "held", started=True)
    limits.add_report(db, accounts.find(db, "other@example.com")["id"], "held", started=False)
    assert other.post("/api/analyses/held/cancel").status_code == 403
    assert client.post("/api/analyses/held/cancel").json() == {"status": "cancelled"}
    assert client.get("/api/account").json()["analyses"]["used"] == 1  # it may have used some quota


def test_questions_are_limited_and_only_answers_count(client, settings, monkeypatch):
    monkeypatch.setattr(settings.config.accounts, "questions_per_day", 2)
    sign_up(client)
    analysis_id = start(client).json()["id"]
    finish(client, analysis_id)
    assert ask(client, analysis_id, "  ").status_code == 422
    with monkeypatch.context() as broken:
        broken.setattr("repolens.api.chat.chat.ask", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            ask(client, analysis_id)
    assert client.get("/api/account").json()["questions"] == {"used": 0, "limit": 2}
    assert [ask(client, analysis_id).status_code for _ in range(3)] == [201, 201, 429]
    assert client.get("/api/account").json()["questions"] == {"used": 2, "limit": 2}
    assert len(client.get(f"/api/analyses/{analysis_id}/chat").json()) == 2


def test_many_questions_at_once_cannot_pass_the_limit(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    db = Database(tmp_path / "test.db")
    account, _ = accounts.sign_up(db, EMAIL, PASSWORD)
    with ThreadPoolExecutor(8) as pool:
        taken = list(pool.map(lambda _: limits.take_question(db, account.id, 5), range(24)))
    assert taken.count(True) == limits.questions_today(db, account.id) == 5
    assert limits.take_question(db, account.id, 0) is False


def test_nobody_sees_the_questions_of_others(client, other):
    sign_up(client)
    sign_up(other, "other@example.com")
    analysis_id = start(client).json()["id"]
    finish(client, analysis_id)
    ask(client, analysis_id, "My private question about add?")
    assert other.get(f"/api/analyses/{analysis_id}").status_code == 200  # the report itself can be shared
    assert other.get(f"/api/analyses/{analysis_id}/chat").json() == []
    assert len(client.get(f"/api/analyses/{analysis_id}/chat").json()) == 1


def test_changing_the_limits_does_not_make_old_analyses_out_of_date(monkeypatch, tmp_path):
    before = analyses.config_hash()
    text = (ROOT / "config.yaml").read_text(encoding="utf-8")
    (tmp_path / "config.yaml").write_text(text.replace("questions_per_day: 30", "questions_per_day: 99"), encoding="utf-8")
    monkeypatch.setattr(analyses, "ROOT", tmp_path)
    assert analyses.config_hash() == before
    (tmp_path / "config.yaml").write_text(text.replace("max_calls: 40", "max_calls: 41"), encoding="utf-8")
    assert analyses.config_hash() != before


# --- a database from the time before there were accounts ---


def test_the_first_account_takes_over_what_was_there(tmp_path):
    path = tmp_path / "old.db"
    old = Database(path)
    for name, status in (("done", "complete"), ("part", "partial"), ("bad", "failed")):
        old.create_analysis(name, "o", name, "a" * 40, "hash", [])
        old.set_status(name, status)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("ALTER TABLE chat_messages DROP COLUMN account_id")
        connection.execute(
            "INSERT INTO chat_messages (analysis_id, created_at, question, answer, citations, answered, model)"
            " VALUES ('done', '', 'old question', '', '[]', 1, '')"
        )
        connection.commit()

    db = Database(path)
    first, _ = accounts.sign_up(db, EMAIL, PASSWORD)
    second, _ = accounts.sign_up(db, "other@example.com", PASSWORD)

    def questions(account):
        with db.connect() as connection:
            rows = connection.execute("SELECT question FROM chat_messages WHERE account_id = ?", (account.id,))
            return [row["question"] for row in rows]

    assert {one["id"] for one in limits.reports(db, first.id)} == {"done", "part"}
    assert limits.analyses_today(db, first.id) == 0  # they do not count
    assert questions(first) == ["old question"]
    assert limits.reports(db, second.id) == [] and questions(second) == []
