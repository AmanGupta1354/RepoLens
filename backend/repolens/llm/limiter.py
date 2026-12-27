"""Keeps us inside each provider's free limits.

Per-minute limits use a sliding window in memory: what did we send in the last 60 seconds?
Daily limits use counters in SQLite, so restarting the server does not forget them.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from repolens.db import Database
from repolens.settings import Config, Limits

WINDOW_SECONDS = 60


class LimitReached(Exception):
    """This model cannot be used soon enough."""


@dataclass
class Sent:
    """One request in the window. Tokens start as an estimate and are corrected afterwards."""

    model: str
    at: float
    tokens: int
    requests: int = 1  # some providers count every text in an embedding batch


class RateLimiter:
    def __init__(
        self,
        config: Config,
        db: Database,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[ZoneInfo], datetime] = datetime.now,
    ):
        self.config, self.db = config, db
        self.clock, self.sleep, self.now = clock, sleep, now
        self.lock = threading.Lock()
        self.recent: dict[str, deque[Sent]] = defaultdict(deque)
        self.blocked_until: dict[str, float] = {}

    def scopes(self, model_name: str) -> list[tuple[str, Limits]]:
        """A request counts against its model and against its provider.

        Two names can stand for one model with different settings. They share its limits, so count by the real ID.
        """
        model = self.config.models[model_name]
        provider = self.config.providers[model.provider]
        return [(f"model:{model.id}", model.limits), (f"provider:{model.provider}", provider.limits)]

    def day(self, model_name: str) -> str:
        provider = self.config.providers[self.config.models[model_name].provider]
        return self.now(ZoneInfo(provider.day_resets_in)).date().isoformat()

    def reserve(self, model_name: str, tokens: int, max_wait: float, requests: int = 1) -> Sent:
        """Wait for a free slot and take it. Raises LimitReached if that takes longer than max_wait."""
        deadline = self.clock() + max_wait
        while True:
            with self.lock:
                self.check_day(model_name, tokens, requests)
                wait = self.seconds_until_free(model_name, tokens, requests)
                if wait <= 0:
                    sent = Sent(model_name, self.clock(), tokens, requests)
                    for scope, _ in self.scopes(model_name):
                        self.recent[scope].append(sent)
                        self.db.add_usage(self.day(model_name), scope, requests, tokens)
                    return sent
            if self.clock() + wait > deadline:
                raise LimitReached(f"rate limit: next free slot in {wait:.0f} s")
            self.sleep(wait)  # outside the lock, so other models are not held up

    def settle(self, sent: Sent, actual_tokens: int) -> None:
        """Replace the estimate with the real token count."""
        with self.lock:
            difference = actual_tokens - sent.tokens
            sent.tokens = actual_tokens
            for scope, _ in self.scopes(sent.model):
                self.db.add_usage(self.day(sent.model), scope, requests=0, tokens=difference)

    def block(self, model_name: str, seconds: float) -> None:
        """The provider told us to wait. Its word beats our own counting."""
        provider_limits = self.config.providers[self.config.models[model_name].provider].limits
        # NVIDIA shares one limit between all its models. Gemini and Groq count each model alone.
        shared = provider_limits != Limits()
        scope = self.scopes(model_name)[1 if shared else 0][0]
        with self.lock:
            self.blocked_until[scope] = max(self.blocked_until.get(scope, 0), self.clock() + seconds)

    def check_day(self, model_name: str, tokens: int, requests: int) -> None:
        for scope, limits in self.scopes(model_name):
            used_requests, used_tokens = self.db.usage(self.day(model_name), scope)
            if limits.rpd is not None and used_requests + requests > limits.rpd:
                raise LimitReached(f"daily limit of {limits.rpd} requests is used up")
            if limits.tpd is not None and used_tokens + tokens > limits.tpd:
                raise LimitReached(f"daily limit of {limits.tpd} tokens is used up")
            if limits.tpm is not None and tokens > limits.tpm:
                raise LimitReached(f"request needs {tokens} tokens, more than the {limits.tpm} allowed per minute")

    def seconds_until_free(self, model_name: str, tokens: int, requests: int) -> float:
        now, wait = self.clock(), 0.0
        for scope, limits in self.scopes(model_name):
            window = self.recent[scope]
            while window and window[0].at <= now - WINDOW_SECONDS:
                window.popleft()
            wait = max(wait, self.blocked_until.get(scope, 0) - now)
            for limit, field, needed in ((limits.rpm, "requests", requests), (limits.tpm, "tokens", tokens)):
                if limit is None:
                    continue
                total = sum(getattr(sent, field) for sent in window) + needed
                for sent in window:  # wait until enough of the oldest requests have left the window
                    if total <= limit:
                        break
                    total -= getattr(sent, field)
                    wait = max(wait, sent.at + WINDOW_SECONDS - now)
        return wait
