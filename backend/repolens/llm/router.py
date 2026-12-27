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
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import NamedTuple, TypeVar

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

EMBED_BATCH = 25  # with 600-token pieces, one batch stays under 30K tokens a minute
MAX_ATTEMPTS = 3  # tries on one model before moving to the next
BACKOFF_SECONDS = 2.0  # doubles after each failure
DAILY_LIMIT_PAUSE = 3600.0  # after "daily quota used up", look again in an hour
BUSY_SECONDS = 10.0  # "high demand, try again later" often passes that fast
REFUSED = {401, 403, 404}  # bad key, no access or no such model: trying again cannot help
WORTH_RETRYING = {408, 409, 425, 429}

Messages = list[dict[str, str]]
Vector = list[float]
Result = TypeVar("Result", llm_client.Completion, llm_client.Embeddings)


class Document(NamedTuple):
    title: str
    text: str


@dataclass(frozen=True)
class LlmRequest:
    role: str
    prompt_version: str  # part of the cache key, so editing a prompt retires its old answers
    system: str
    user: str
    schema: type[BaseModel] | None = None  # set this to get checked JSON back
    max_output_tokens: int = 1000
    max_wait: float = 60.0  # how long to queue for a free slot before trying the next model
    avoid_model: str | None = None  # never asked: a model must not check its own finding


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
                self.note(name, request.role, budget, "fallback", str(failure))
                log.warning("%s: %s failed (%s)", request.role, name, failure)
                continue
            self.db.cache_reply(self.cache_key(name, request, messages), reply.text)
            return reply
        raise AllModelsFailed(request.role, reasons)

    def candidates(self, request: LlmRequest) -> list[str]:
        config = self.settings.config
        avoided = config.models[request.avoid_model].id if request.avoid_model else None
        # Two names can stand for one model with different settings, so compare the real IDs.
        return [name for name in config.roles[request.role] if config.models[name].id != avoided]

    def public_name(self, name: str) -> str:
        """The model's real name without its maker. The names in config.yaml mean nothing to a reader."""
        return self.settings.config.models[name].id.split("/")[-1]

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
            self.note(name, request.role, budget, "repair", f"invalid JSON: {short(problem)}")
            repair = f"That reply was not valid: {short(problem)}\nSend the corrected JSON object only."
        messages = [*messages, {"role": "assistant", "content": text}, {"role": "user", "content": repair}]
        text = self.send(name, request, messages, budget)
        try:
            return LlmReply(name, text, parse_json(text, request.schema))
        except ValueError as problem:
            raise ModelFailed(f"invalid JSON after one repair: {short(problem)}") from None

    def send(self, name: str, request: LlmRequest, messages: Messages, budget: Budget) -> str:
        model = self.settings.config.models[name]
        tokens = sum(estimate_tokens(m["content"]) for m in messages) + request.max_output_tokens + model.thinking_tokens

        def chat(client: OpenAI) -> llm_client.Completion:
            return llm_client.stream_chat(
                client, model, messages, request.max_output_tokens, self.clock, request.schema
            )

        return self.call(name, request.role, chat, tokens, request.max_wait, budget).text

    def call(
        self,
        name: str,
        role: str,
        send: Callable[[OpenAI], Result],
        tokens: int,
        max_wait: float,
        budget: Budget,
        requests: int = 1,
    ) -> Result:
        """Send to one model, retrying short problems. Raises ModelFailed when it is time to move on."""
        provider = self.settings.config.models[name].provider
        if provider not in self.clients:
            raise ModelFailed(self.settings.why_unusable(provider))
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if not self.breaker.allows(name):
                raise ModelFailed("paused after repeated failures")
            if not budget.take(name):
                raise ModelFailed("its share of this analysis's budget is used up")
            try:
                sent = self.limiter.reserve(name, tokens, max_wait, requests)
            except LimitReached as limit:
                budget.give_back(name)
                raise ModelFailed(str(limit)) from None

            started = self.clock()
            try:
                done = send(self.clients[provider])
            except (OpenAIError, httpx.HTTPError) as error:
                reason = llm_client.describe_error(error, self.settings)
                self.note(name, role, budget, "error", reason, seconds=self.clock() - started)
                self.sleep(self.seconds_before_retry(name, error, reason, attempt, max_wait))
                continue

            self.limiter.settle(sent, done.input_tokens + done.output_tokens)
            self.note(
                name, role, budget, "error" if done.problem else "ok", done.problem,
                input_tokens=done.input_tokens, output_tokens=done.output_tokens, seconds=self.clock() - started,
            )  # fmt: skip
            if done.problem:
                self.breaker.failure(name)
                raise ModelFailed(done.problem)
            self.breaker.success(name)
            return done
        raise ModelFailed(f"failed {MAX_ATTEMPTS} times, last: {reason}")

    def embed_documents(self, documents: list[Document], budget: Budget) -> Iterator[tuple[str, int, list[Vector]]]:
        """Yield (model, position of the first document, vectors) for each batch, most important first.

        All vectors come from one model, because vectors from different models cannot be
        compared. If that model stops halfway, we stop too and keep what we have.
        """
        reasons = []
        for name in self.settings.config.roles["embeddings"]:
            started = False
            wanted = documents[: self.settings.config.models[name].max_texts]
            try:
                for start in range(0, len(wanted), EMBED_BATCH):
                    vectors = self.embed(name, wanted[start : start + EMBED_BATCH], budget)
                    started = True
                    yield name, start, vectors
                return
            except ModelFailed as failure:
                reasons.append(f"{name}: {failure}")
                self.note(name, "embeddings", budget, "stopped" if started else "fallback", str(failure))
                if started:
                    return
        raise AllModelsFailed("embeddings", reasons)

    def embed_question(self, name: str, question: str, budget: Budget, max_wait: float) -> Vector:
        """Embed with the model that built the index. Raises ModelFailed, never tries another model."""
        return self.embed(name, [Document("", question)], budget, max_wait, is_question=True)[0]

    def embed(
        self, name: str, documents: list[Document], budget: Budget, max_wait: float = 90, is_question: bool = False
    ) -> list[Vector]:
        model = self.settings.config.models[name]
        template = model.query_template if is_question else model.document_template
        extra = model.query_params if is_question else model.document_params
        texts = [template.replace("{title}", d.title or "none").replace("{text}", d.text) for d in documents]
        keys = [hashlib.sha256(json.dumps([model.id, model.params, extra, t]).encode()).hexdigest() for t in texts]

        known = self.db.cached_vectors(keys)
        missing = {key: text for key, text in zip(keys, texts) if key not in known}
        if missing:
            tokens = sum(estimate_tokens(text) for text in missing.values())
            count = len(missing) if model.each_text_is_a_request else 1

            def send(client: OpenAI) -> llm_client.Embeddings:
                return llm_client.embed_texts(client, model, list(missing.values()), extra)

            new = dict(zip(missing, self.call(name, "embeddings", send, tokens, max_wait, budget, count).vectors))
            self.db.cache_vectors(new)
            known |= new
        return [known[key] for key in keys]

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

        if status == 503 and attempt == 1:
            return BUSY_SECONDS  # parallel requests are refused together, so counting them would pause the model

        self.breaker.failure(name, serious=status in REFUSED)
        if status is not None and status < 500 and status not in WORTH_RETRYING:
            raise ModelFailed(reason)
        return backoff

    def note(self, name: str, role: str, budget: Budget, status: str, reason: str, **numbers) -> None:
        """Log what happened. Reasons have already had keys removed.

        "ok" and "error" are real requests. "repair" and "fallback" explain what was decided next.
        """
        self.db.log_llm_call(
            analysis_id=budget.analysis_id, role=role, model=name, status=status, reason=reason, **numbers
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
    text = text[max(text.find("{"), 0) :]
    if not text.startswith("{"):
        raise ValueError("there is no JSON object in it")
    # Some models add an extra bracket or a remark, so read the first complete object and stop there.
    _, end = json.JSONDecoder().raw_decode(text)
    return schema.model_validate_json(text[:end])


def short(problem: ValueError) -> str:
    if isinstance(problem, ValidationError):
        errors = problem.errors(include_url=False, include_input=False, include_context=False)
        places = (f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['msg']}" for e in errors[:5])
        return "; ".join(places)[:500]
    return str(problem)[:500]
