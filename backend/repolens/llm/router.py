"""Sends a request to the best model that can answer it.

For each model of the role, in order: is it usable, is there budget, is there a free slot?
Then send, check the answer, and move to the next model if anything goes wrong.
"""

import hashlib
import json
import logging
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from openai import APIStatusError, OpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from repolens.db import Database
from repolens.llm import client as llm_client
from repolens.llm.breaker import CircuitBreaker
from repolens.llm.budget import Budget
from repolens.llm.limiter import LimitReached, RateLimiter
from repolens.settings import Settings
from repolens.tokens import estimate_tokens

log = logging.getLogger("repolens.llm")

MAX_ATTEMPTS = 3  # tries on one model before moving to the next
BACKOFF_SECONDS = 2.0  # doubles after each failure
DAILY_LIMIT_PAUSE = 3600.0  # after "daily quota used up", look again in an hour
REFUSED = {401, 403, 404}  # bad key, no access or no such model: trying again cannot help
WORTH_RETRYING = {408, 409, 425, 429}

Messages = list[dict[str, str]]


@dataclass(frozen=True)
class LlmRequest:
    role: str
    prompt_version: str  # part of the cache key, so editing a prompt retires its old answers
    system: str
    user: str
    schema: type[BaseModel] | None = None  # set this to get checked JSON back
    max_output_tokens: int = 1000
    max_wait: float = 60.0  # how long to queue for a free slot before trying the next model
    avoid_model: str | None = None  # used last: the verifier should not be the model that wrote the finding


@dataclass(frozen=True)
class LlmReply:
    model: str
    text: str
    data: BaseModel | None = None
    cached: bool = False


class ModelFailed(Exception):
    """One model could not answer. The next one gets a turn."""


class AllModelsFailed(Exception):
    def __init__(self, role: str, reasons: list[str]):
        self.reasons = reasons
        super().__init__(f"No model could answer for role '{role}'. " + "; ".join(reasons))


class LlmRouter:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        http_client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.settings, self.db = settings, db
        self.clock, self.sleep = clock, sleep
        self.limiter = RateLimiter(settings.config, db, clock, sleep)
        self.breaker = CircuitBreaker(clock)
        self.clients: dict[str, OpenAI] = {
            name: llm_client.make_client(settings, name, http_client)
            for name in settings.config.providers
            if settings.why_unusable(name) is None
        }

    def ask(self, request: LlmRequest, budget: Budget) -> LlmReply:
        """Return the first good answer. Raises BudgetExhausted or AllModelsFailed."""
        names = self.candidates(request)
        messages = build_messages(request)
        for name in names:  # any earlier answer is free, so look for one before sending anything
            text = self.db.cached_reply(self.cache_key(name, request, messages))
            if text is not None:
                return LlmReply(name, text, parse_json(text, request.schema) if request.schema else None, cached=True)

        reasons = []
        for name in names:
            try:
                reply = self.ask_model(name, request, messages, budget)
            except ModelFailed as failure:
                reasons.append(f"{name}: {failure}")
                self.note(name, request, budget, "fallback", str(failure))
                log.warning("%s: %s failed (%s)", request.role, name, failure)
                continue
            self.db.cache_reply(self.cache_key(name, request, messages), reply.text)
            return reply
        raise AllModelsFailed(request.role, reasons)

    def candidates(self, request: LlmRequest) -> list[str]:
        names = self.settings.config.roles[request.role]
        return sorted(names, key=lambda name: name == request.avoid_model)  # sorting keeps the order otherwise

    def cache_key(self, name: str, request: LlmRequest, messages: Messages) -> str:
        model = self.settings.config.models[name]
        parts = [model.id, model.params, request.prompt_version, messages, request.max_output_tokens]
        return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()

    def ask_model(self, name: str, request: LlmRequest, messages: Messages, budget: Budget) -> LlmReply:
        text = self.send(name, request, messages, budget)
        if request.schema is None:
            return LlmReply(name, text)
        try:
            return LlmReply(name, text, parse_json(text, request.schema))
        except ValueError as problem:
            self.note(name, request, budget, "repair", f"invalid JSON: {short(problem)}")
            repair = f"That reply was not valid: {short(problem)}\nSend the corrected JSON object only."
        messages = [*messages, {"role": "assistant", "content": text}, {"role": "user", "content": repair}]
        text = self.send(name, request, messages, budget)
        try:
            return LlmReply(name, text, parse_json(text, request.schema))
        except ValueError as problem:
            raise ModelFailed(f"invalid JSON after one repair: {short(problem)}") from None

    def send(self, name: str, request: LlmRequest, messages: Messages, budget: Budget) -> str:
        """Send to one model, retrying short problems. Raises ModelFailed when it is time to move on."""
        model = self.settings.config.models[name]
        if model.provider not in self.clients:
            raise ModelFailed(self.settings.why_unusable(model.provider))
        tokens = sum(estimate_tokens(m["content"]) for m in messages) + request.max_output_tokens + model.thinking_tokens

        for attempt in range(1, MAX_ATTEMPTS + 1):
            if not self.breaker.allows(name):
                raise ModelFailed("paused after repeated failures")
            if not budget.take(name):
                raise ModelFailed("its share of this analysis's budget is used up")
            try:
                sent = self.limiter.reserve(name, tokens, request.max_wait)
            except LimitReached as limit:
                budget.give_back(name)
                raise ModelFailed(str(limit)) from None

            started = self.clock()
            try:
                done = llm_client.stream_chat(
                    self.clients[model.provider], model, messages, request.max_output_tokens, self.clock
                )
            except (OpenAIError, httpx.HTTPError) as error:
                reason = llm_client.describe_error(error, self.settings)
                self.note(name, request, budget, "error", reason, seconds=self.clock() - started)
                wait = self.seconds_before_retry(name, error, reason, attempt, request.max_wait)
                self.sleep(wait)
                continue

            self.limiter.settle(sent, done.input_tokens + done.output_tokens)
            problem = "ran out of output room" if done.cut_off else "" if done.text else "sent an empty reply"
            self.note(
                name, request, budget, "error" if problem else "ok", problem,
                input_tokens=done.input_tokens, output_tokens=done.output_tokens, seconds=self.clock() - started,
            )  # fmt: skip
            if problem:
                self.breaker.failure(name)
                raise ModelFailed(problem)
            self.breaker.success(name)
            return done.text
        raise ModelFailed(f"failed {MAX_ATTEMPTS} times, last: {reason}")

    def seconds_before_retry(self, name: str, error: Exception, reason: str, attempt: int, max_wait: float) -> float:
        """Decide between trying again and giving up on this model."""
        if llm_client.is_timeout(error):
            self.breaker.failure(name, serious=True)  # it already cost us a long wait
            raise ModelFailed(reason)

        status = error.status_code if isinstance(error, APIStatusError) else None
        backoff = random.uniform(0.5, 1.0) * BACKOFF_SECONDS * 2 ** (attempt - 1)  # jitter spreads out parallel retries
        if status == 429:  # a limit, not a fault, so the breaker does not count it
            if llm_client.is_daily_limit(error):
                self.limiter.block(name, DAILY_LIMIT_PAUSE)
                raise ModelFailed(reason)
            wait = max(llm_client.retry_after(error) or 0, backoff)
            self.limiter.block(name, wait)
            if wait > max_wait:
                raise ModelFailed(reason)
            return wait

        self.breaker.failure(name, serious=status in REFUSED)
        if status is not None and status < 500 and status not in WORTH_RETRYING:
            raise ModelFailed(reason)
        return backoff

    def note(self, name: str, request: LlmRequest, budget: Budget, status: str, reason: str, **numbers) -> None:
        """Log what happened. Reasons have already had keys removed.

        "ok" and "error" are real requests. "repair" and "fallback" explain what was decided next.
        """
        self.db.log_llm_call(
            analysis_id=budget.analysis_id, role=request.role, model=name, status=status, reason=reason, **numbers
        )


def build_messages(request: LlmRequest) -> Messages:
    system = request.system
    if request.schema:
        schema = json.dumps(request.schema.model_json_schema(), separators=(",", ":"))
        system += f"\n\nReply with one JSON object and nothing else. It must match this JSON Schema:\n{schema}"
    return [{"role": "system", "content": system}, {"role": "user", "content": request.user}]


def parse_json(text: str, schema: type[BaseModel]) -> BaseModel:
    """Find the JSON object in a reply and check it. Raises ValueError with a reason the model can act on."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("there is no JSON object in it")
    return schema.model_validate_json(text[start : end + 1])


def short(problem: ValueError) -> str:
    if isinstance(problem, ValidationError):
        errors = problem.errors(include_url=False, include_input=False, include_context=False)
        places = (f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['msg']}" for e in errors[:5])
        return "; ".join(places)[:500]
    return str(problem)[:500]
