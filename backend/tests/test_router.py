"""Router tests against a fake server. No keys, no network and no real waiting."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from pydantic import BaseModel

from repolens.db import Database
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.router import BUSY_SECONDS, AllModelsFailed, LlmRequest, LlmRouter, parse_json
from test_limits import FakeClock

GOOD = '{"answer": "yes", "score": 3}'


class Answer(BaseModel):
    answer: str
    score: int


def reply(text, finish="stop", usage=(10, 5, 15)):
    """A streamed reply, split into two pieces as real providers do."""
    half = len(text) // 2
    chunks = [{"choices": [{"index": 0, "delta": {"content": part}}]} for part in (text[:half], text[half:])]
    chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
    if usage:
        names = ("prompt_tokens", "completion_tokens", "total_tokens")
        chunks.append({"choices": [], "usage": dict(zip(names, usage))})
    base = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "m"}
    body = "".join(f"data: {json.dumps(base | chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=body.encode())


def error(status, message="problem", headers=None):
    return httpx.Response(status, headers=headers, json={"error": {"message": message}})


class FakeServer:
    """Plays back scripted answers for each model. The last one repeats."""

    def __init__(self):
        self.script, self.requests = {}, []

    def __call__(self, request):
        body = json.loads(request.content)
        self.requests.append(body)
        answers = self.script[body["model"]]
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, type) and issubclass(answer, httpx.HTTPError):
            raise answer("simulated", request=request)
        return answer() if callable(answer) else answer

    @property
    def models(self):
        return [body["model"] for body in self.requests]


class World:
    """Everything one test needs."""

    def __init__(self, settings, path):
        self.settings, self.db, self.clock, self.server = settings, Database(path), FakeClock(), FakeServer()
        settings.config.roles["reviewer"] = ["kimi", "glm", "nemotron", "flash_lite"]  # so config.yaml can change its order
        self.budget = Budget.for_analysis(settings.config, "analysis-1")
        self.router = self.new_router()

    def new_router(self):
        http = httpx.Client(transport=httpx.MockTransport(self.server))
        return LlmRouter(self.settings, self.db, http, self.clock, self.clock.sleep)

    def answers(self, **by_name):
        self.server.script = {self.settings.config.models[name].id: list(a) for name, a in by_name.items()}

    def ask(self, role="reviewer", **options):
        options = {"prompt_version": "v1", "system": "Be brief.", "user": "Is it ok?"} | options
        return self.router.ask(LlmRequest(role=role, **options), self.budget)

    def log(self):
        return [(row["model"], row["status"], row["reason"]) for row in self.db.llm_calls("analysis-1")]


@pytest.fixture
def world(settings, tmp_path):
    return World(settings, tmp_path / "test.db")


KIMI, GLM = "moonshotai/kimi-k3.1-pro", "z-ai/glm-5.3-flash"


def test_first_choice_answers(world):
    world.answers(kimi=[lambda: reply("All good")])
    result = world.ask()
    assert (result.model, result.text, result.cached) == ("kimi", "All good", False)
    row = world.db.llm_calls("analysis-1")[0]
    assert (row["role"], row["model"], row["status"], row["input_tokens"], row["output_tokens"]) == (
        "reviewer", "kimi", "ok", 10, 5,
    )  # fmt: skip


# --- 429 ---


def test_429_waits_as_long_as_the_provider_asks(world):
    world.answers(kimi=[lambda: error(429, headers={"retry-after": "7"}), lambda: reply("ok")])
    assert world.ask().model == "kimi"
    assert world.clock.waits == [7]


def test_429_reads_geminis_retry_delay(world):
    body = [{"error": {"code": 429, "message": "slow down", "details": [{"retryDelay": "12s"}]}}]
    world.answers(flash_lite=[lambda: httpx.Response(429, json=body), lambda: reply("ok")])
    assert world.ask("file_notes").model == "flash_lite"
    assert world.clock.waits == [12]


def test_429_with_a_long_wait_falls_back_and_is_remembered(world):
    world.answers(gpt_oss=[lambda: error(429, headers={"retry-after": "50"})], flash_lite=[lambda: reply("ok")])
    assert world.ask("chat", max_wait=3).model == "flash_lite"
    assert world.ask("chat", max_wait=3, user="Another?").model == "flash_lite"
    assert world.server.models.count("openai/gpt-oss-120b") == 1  # not asked again while it is blocked
    assert world.clock.waits == []


def test_daily_429_is_not_retried(world):
    message = "Quota exceeded for quotaId GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    down = [lambda: error(400)]
    world.answers(flash_lite_careful=down, nemotron=down,
                  hydrogen=[lambda: error(429, message, {"retry-after": "5"})], glm=[lambda: reply("ok")])  # fmt: skip
    assert world.ask("verifier").model == "glm"
    assert world.server.models[-2:] == ["gemini-4-hydrogen", GLM]


def test_429_forever_moves_on_after_three_tries(world):
    world.answers(kimi=[lambda: error(429)], glm=[lambda: reply("ok")])
    assert world.ask().model == "glm"
    assert world.server.models == [KIMI] * 3 + [GLM]


# --- timeouts and broken servers ---


@pytest.mark.parametrize("problem", [httpx.ReadTimeout, httpx.ConnectTimeout])
def test_timeout_falls_back_at_once_and_pauses_the_model(world, problem):
    world.answers(kimi=[problem], glm=[lambda: reply("ok")])
    assert world.ask().model == "glm"
    assert world.ask(user="Another?").model == "glm"
    assert world.server.models == [KIMI, GLM, GLM]
    assert ("kimi", "error", "timed out") in world.log()
    assert ("kimi", "fallback", "paused after repeated failures") in world.log()


def test_server_errors_are_retried_with_growing_random_waits(world):
    world.answers(kimi=[lambda: error(502), lambda: error(500), lambda: reply("ok")])
    assert world.ask().model == "kimi"
    first, second = world.clock.waits
    assert 1 <= first <= 2 and 2 <= second <= 4


def test_an_overloaded_model_gets_a_moment(world):
    """Parallel requests are refused together. That must not pause a model that is back ten seconds later."""
    for number in range(4):
        world.answers(kimi=[lambda: error(503), lambda: reply("ok")])
        assert world.ask(user=f"Question {number}").model == "kimi"
    assert world.clock.waits == [BUSY_SECONDS] * 4


def test_a_model_that_stays_overloaded_is_paused(world):
    world.answers(kimi=[lambda: error(503)], glm=[lambda: reply("ok")])
    assert [world.ask(user=f"Question {number}").model for number in range(3)] == ["glm"] * 3
    assert "paused after repeated failures" in str(world.log())


def test_a_reply_that_breaks_off_is_retried(world):
    class Broken(httpx.SyncByteStream):
        def __iter__(self):
            yield b'data: {"id":"x","choices":[{"index":0,"delta":{"content":"half an ans"}}]}\n\n'
            raise httpx.RemoteProtocolError("connection lost")

    headers = {"content-type": "text/event-stream"}
    world.answers(kimi=[lambda: httpx.Response(200, headers=headers, stream=Broken()), lambda: reply("whole answer")])
    assert world.ask().text == "whole answer"


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_refused_requests_are_not_retried(world, status):
    world.answers(kimi=[lambda: error(status)], glm=[lambda: reply("ok")])
    assert world.ask().model == "glm"
    assert world.server.models == [KIMI, GLM]


@pytest.mark.parametrize("bad", [lambda: reply(""), lambda: reply("half", finish="length")])
def test_empty_and_cut_off_replies_are_failures(world, bad):
    world.answers(kimi=[bad], glm=[lambda: reply("ok")])
    assert world.ask().model == "glm"


# --- JSON ---


def test_good_json_is_checked_and_the_schema_is_sent(world):
    world.answers(kimi=[lambda: reply(f"<think>{{hmm}}</think>Here you go:\n```json\n{GOOD}\n```")])
    assert world.ask(schema=Answer).data == Answer(answer="yes", score=3)
    assert '"score"' in world.server.requests[0]["messages"][0]["content"]


def test_bad_json_gets_one_repair(world):
    world.answers(kimi=[lambda: reply('{"answer": "yes", "score": "many"}'), lambda: reply(GOOD)])
    result = world.ask(schema=Answer)
    assert (result.model, result.data.score, world.budget.calls) == ("kimi", 3, 2)
    repair = world.server.requests[1]["messages"]
    assert repair[-2]["role"] == "assistant"
    assert "score" in repair[-1]["content"] and "integer" in repair[-1]["content"]


def test_bad_json_twice_falls_back(world):
    world.answers(kimi=[lambda: reply("I cannot do that")], glm=[lambda: reply(GOOD)])
    assert world.ask(schema=Answer).model == "glm"
    assert world.server.models == [KIMI, KIMI, GLM]
    assert ("kimi", "fallback", "invalid JSON after one repair: there is no JSON object in it") in world.log()


def test_text_after_the_json_is_ignored():
    """Seen live: Nemotron ended a good answer with one bracket too many."""
    for extra in ("}", "]}", "\n```\nUse {braces} with care."):
        assert parse_json(GOOD + extra, Answer).score == 3


def test_parse_json_rejects_what_does_not_fit():
    for text in ("", "}{", "[1, 2]", '{"answer": "yes"}', '{"answer": "yes"}, "score": 3}'):
        with pytest.raises(ValueError):
            parse_json(text, Answer)


# --- cache ---


def test_same_question_is_answered_from_the_cache(world):
    world.answers(kimi=[lambda: reply(GOOD)])
    world.ask(schema=Answer)
    world.router = world.new_router()  # the cache survives a restart
    again = world.ask(schema=Answer)
    assert (again.cached, again.data.score) == (True, 3)
    assert (len(world.server.requests), world.budget.calls) == (1, 1)


def test_a_new_prompt_version_or_input_is_a_new_question(world):
    world.answers(kimi=[lambda: reply("ok")])
    for change in ({}, {"prompt_version": "v2"}, {"user": "Other?"}, {"system": "Be long."}):
        assert world.ask(**change).cached is False


def test_an_earlier_fallback_answer_is_reused(world):
    world.answers(kimi=[httpx.ReadTimeout], glm=[lambda: reply("ok")])
    world.ask()
    assert world.ask().cached is True
    assert len(world.server.requests) == 2


def test_failures_are_never_cached(world):
    world.answers(kimi=[lambda: error(400), lambda: reply("ok")], glm=[lambda: error(400)],
                  nemotron=[lambda: error(400)], flash_lite=[lambda: error(400)])  # fmt: skip
    with pytest.raises(AllModelsFailed):
        world.ask()
    assert world.ask().text == "ok"


# --- budget ---


def test_the_analysis_stops_at_40_calls(world):
    world.answers(kimi=[lambda: reply("ok")])
    world.settings.config.providers["nvidia"].limits.rpm = None
    with ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(world.ask, user=f"Question {i}") for i in range(50)]
    failed = [job for job in jobs if isinstance(job.exception(), BudgetExhausted)]
    assert (len(world.server.requests), len(failed)) == (40, 10)


def test_hydrogen_gets_at_most_6_calls_per_analysis(world):
    down = [lambda: error(400)]
    world.answers(flash_lite_careful=down, nemotron=down, hydrogen=[lambda: reply("ok")], glm=[lambda: reply("ok")])
    used = [world.ask("verifier", user=f"Finding {i}").model for i in range(8)]
    assert used == ["hydrogen"] * 6 + ["glm"] * 2


def test_waiting_in_vain_costs_no_budget(world):
    world.router.limiter.block("gpt_oss", 100)
    world.answers(flash_lite=[lambda: reply("ok")])
    world.ask("chat", max_wait=1)
    assert dict(world.budget.used) == {"gpt_oss": 0, "flash_lite": 1}


# --- choosing models ---


def test_a_model_never_checks_its_own_work(world):
    world.answers(flash_lite=[lambda: error(400)], glm=[lambda: reply("ok")], nemotron=[lambda: reply("ok")])
    assert world.ask("verifier", avoid_model="glm").model == "nemotron"
    world.answers(hydrogen=[lambda: error(400)], glm=[lambda: error(400)], flash_lite=[lambda: error(400)], nemotron=[lambda: reply("ok")])
    for name in ("nemotron", "nemotron_fast"):  # one model under two names
        with pytest.raises(AllModelsFailed) as failure:
            world.ask("verifier", avoid_model=name, prompt_version=name)
        assert not any("nemotron" in reason for reason in failure.value.reasons)


def test_providers_without_a_key_are_skipped(make_settings, tmp_path):
    world = World(make_settings(GEMINI_API_KEY="fake-gemini-key"), tmp_path / "x.db")
    world.answers(flash_lite=[lambda: reply("ok")])
    assert world.ask().model == "flash_lite"
    assert ("kimi", "fallback", "NVIDIA_API_KEY is not set in .env") in world.log()


def test_when_everything_fails_the_reasons_are_listed_without_keys(world):
    leak = lambda: error(401, "bad key fake-nvidia-key")  # noqa: E731
    world.answers(kimi=[leak], glm=[leak], nemotron=[leak], flash_lite=[lambda: error(401, "bad key fake-gemini-key")])
    with pytest.raises(AllModelsFailed) as failure:
        world.ask()
    assert len(failure.value.reasons) == 4
    stored = "\n".join(sqlite3.connect(world.db.path).iterdump())
    assert "[hidden key]" in stored
    assert "fake-" not in str(failure.value) + stored


def test_model_options_are_sent(world):
    world.answers(gpt_oss=[lambda: reply("ok", usage=None)])
    world.ask("chat", max_output_tokens=700)
    sent = world.server.requests[0]
    assert (sent["reasoning_effort"], sent["max_tokens"]) == ("low", 1200)  # 700 plus room to think
    assert world.db.llm_calls("analysis-1")[0]["output_tokens"] > 0  # estimated when the provider is silent


def test_json_is_forced_only_where_the_model_supports_it(world):
    world.answers(nemotron=[lambda: reply(GOOD)], kimi=[lambda: reply(GOOD)])
    world.ask(schema=Answer)
    world.settings.config.roles["reviewer"] = ["nemotron"]
    world.ask(schema=Answer, user="Second question")
    world.ask(user="No schema")
    kimi, nemotron, plain = world.server.requests
    assert "response_format" not in kimi and "response_format" not in plain
    assert nemotron["response_format"]["json_schema"]["schema"] == Answer.model_json_schema()
    assert nemotron["reasoning_budget"] == 2000  # the model's own options are still sent
    assert "response_format" not in world.settings.config.models["nemotron"].params  # and not changed for later requests
