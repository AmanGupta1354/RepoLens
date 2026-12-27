"""Rate limiter, circuit breaker and budget, tested with a fake clock so nothing really waits."""

import threading
from datetime import datetime

import pytest

from repolens.db import Database
from repolens.llm.breaker import COOLDOWN_SECONDS, CircuitBreaker
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.limiter import LimitReached, RateLimiter


class FakeClock:
    def __init__(self):
        self.time = 1000.0
        self.waits = []

    def __call__(self):
        return self.time

    def sleep(self, seconds):
        self.waits.append(round(seconds, 1))
        self.time += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test.db")


@pytest.fixture
def limiter(settings, db, clock):
    return RateLimiter(settings.config, db, clock, clock.sleep)


def test_requests_per_minute(limiter, clock):
    for _ in range(5):  # Hydrogen allows 5 a minute
        limiter.reserve("hydrogen", 100, max_wait=60)
    assert clock.waits == []
    limiter.reserve("hydrogen", 100, max_wait=60)
    assert clock.waits == [60]


def test_one_model_under_two_names_has_one_limit(limiter, clock, settings, db):
    for number in range(15):  # Google allows 15 a minute for the model, whatever we call it
        limiter.reserve(("flash_lite", "flash_lite_careful")[number % 2], 100, max_wait=60)
    assert clock.waits == [] and db.usage(limiter.day("flash_lite"), "model:gemini-3.5-flash-lite")[0] == 15
    limiter.reserve("flash_lite_careful", 100, max_wait=60)
    assert clock.waits == [60]
    names = [settings.config.models[name] for name in ("flash_lite", "flash_lite_careful")]
    assert names[0].id == names[1].id and names[0].limits == names[1].limits


def test_gives_up_when_the_wait_is_too_long(limiter):
    for _ in range(5):
        limiter.reserve("hydrogen", 100, max_wait=60)
    with pytest.raises(LimitReached, match="next free slot in 60 s"):
        limiter.reserve("hydrogen", 100, max_wait=3)


def test_tokens_per_minute_wait_only_as_long_as_needed(limiter, clock):
    limiter.reserve("gpt_oss", 3000, max_wait=0)  # Groq allows 8,000 a minute
    clock.time += 20
    limiter.reserve("gpt_oss", 4000, max_wait=0)
    limiter.reserve("gpt_oss", 4000, max_wait=60)
    assert clock.waits == [40]  # only the first request had to leave the window


def test_real_token_counts_replace_the_estimate(limiter, db):
    sent = limiter.reserve("gpt_oss", 7000, max_wait=0)
    limiter.settle(sent, 1000)
    limiter.reserve("gpt_oss", 6000, max_wait=0)  # fits only because the first one was corrected
    assert db.usage(limiter.day("gpt_oss"), "model:openai/gpt-oss-120b") == (2, 7000)


def test_a_request_that_can_never_fit_is_refused_at_once(limiter):
    with pytest.raises(LimitReached, match="more than the 8000 allowed"):
        limiter.reserve("gpt_oss", 9000, max_wait=600)


def test_nvidia_models_share_one_limit(limiter, clock):
    for name in ["kimi", "glm"] * 20:
        limiter.reserve(name, 10, max_wait=0)
    with pytest.raises(LimitReached):
        limiter.reserve("nemotron", 10, max_wait=1)
    limiter.reserve("flash_lite", 10, max_wait=0)  # another provider is not affected


def test_daily_counters_survive_a_restart(settings, db, limiter, clock):
    for _ in range(20):
        clock.time += 60
        limiter.reserve("hydrogen", 10, max_wait=0)
    restarted = RateLimiter(settings.config, db, clock, clock.sleep)
    with pytest.raises(LimitReached, match="daily limit of 20 requests"):
        restarted.reserve("hydrogen", 10, max_wait=600)


def test_the_day_follows_the_providers_time_zone(settings, db, clock):
    noon_in_india = datetime.fromisoformat("2026-12-26T12:00:00+05:30")
    limiter = RateLimiter(settings.config, db, clock, clock.sleep, now=noon_in_india.astimezone)
    assert limiter.day("hydrogen") == "2026-12-25"  # still the evening before in California
    assert limiter.day("gpt_oss") == "2026-12-26"


def test_a_providers_own_wait_time_is_respected(limiter, clock):
    limiter.block("kimi", 30)
    limiter.reserve("glm", 10, max_wait=60)  # NVIDIA counts all its models together
    limiter.block("flash_lite", 50)
    limiter.reserve("hydrogen", 10, max_wait=0)  # Gemini counts each model alone
    assert clock.waits == [30]


def test_breaker_opens_after_three_failures_and_tests_again_later(clock):
    breaker = CircuitBreaker(clock)
    for _ in range(2):
        breaker.failure("kimi")
    assert breaker.allows("kimi")
    breaker.failure("kimi")
    assert not breaker.allows("kimi") and breaker.allows("glm")
    clock.time += COOLDOWN_SECONDS
    assert breaker.allows("kimi")  # one trial request
    assert not breaker.allows("kimi")  # everyone else keeps waiting
    breaker.success("kimi")
    assert breaker.allows("kimi")


def test_a_success_resets_the_failure_count(clock):
    breaker = CircuitBreaker(clock)
    for _ in range(5):
        breaker.failure("kimi")
        breaker.failure("kimi")
        breaker.success("kimi")
    assert breaker.allows("kimi")


def test_budget_holds_when_many_threads_spend_at_once():
    budget, results = Budget(40, {"hydrogen": 6}), []

    def spend(model):
        try:
            results.append((model, budget.take(model)))
        except BudgetExhausted:
            results.append((model, "exhausted"))

    threads = [threading.Thread(target=spend, args=(m,)) for m in ["hydrogen"] * 30 + ["glm"] * 60]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert budget.calls == 40
    assert budget.used["hydrogen"] <= 6
    assert sum(paid is True for _, paid in results) == 40
