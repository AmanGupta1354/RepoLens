"""Caps how many LLM calls one analysis may make."""

import threading
import time
from collections import Counter
from collections.abc import Callable

from repolens.settings import Config


class BudgetExhausted(Exception):
    """No calls are left. The caller should return what it has and mark the result as partial."""


class Budget:
    def __init__(
        self,
        max_calls: int,
        max_calls_per_model: dict[str, int] | None = None,
        analysis_id: str | None = None,
        max_seconds: float = float("inf"),
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_calls = max_calls
        self.max_calls_per_model = max_calls_per_model or {}
        self.analysis_id = analysis_id
        self.clock = clock
        self.deadline = clock() + max_seconds
        self.lock = threading.Lock()  # stages make calls in parallel
        self.used: Counter[str] = Counter()

    @classmethod
    def for_analysis(cls, config: Config, analysis_id: str) -> "Budget":
        limits = config.budget
        return cls(limits.max_calls, limits.max_calls_per_model, analysis_id, limits.max_seconds)

    @classmethod
    def for_embeddings(cls, config: Config, analysis_id: str) -> "Budget":
        """Embedding requests are cheap and counted apart from the 40 LLM calls, but share the time limit."""
        return cls(1000, analysis_id=analysis_id, max_seconds=config.budget.max_seconds)

    @classmethod
    def for_chat(cls, analysis_id: str) -> "Budget":
        """One question. Chat happens after the analysis, so it does not use the analysis budget."""
        return cls(6, analysis_id=analysis_id)

    @property
    def calls(self) -> int:
        return self.used.total()

    @property
    def left(self) -> int:
        return self.max_calls - self.calls

    def take(self, model: str) -> bool:
        """Pay for one request. Returns False if only this model's share is used up."""
        with self.lock:
            if self.calls >= self.max_calls:
                raise BudgetExhausted(f"The limit of {self.max_calls} model calls was reached.")
            if self.clock() > self.deadline:
                raise BudgetExhausted("The time limit was reached.")
            if self.used[model] >= self.max_calls_per_model.get(model, self.max_calls):
                return False
            self.used[model] += 1
            return True

    def end_now(self) -> None:
        """Refuse all further calls."""
        self.deadline = float("-inf")

    @property
    def ended(self) -> bool:
        """Somebody stopped the analysis. This is not the same as reaching a limit."""
        return self.deadline == float("-inf")

    def give_back(self, model: str) -> None:
        """The request was never sent."""
        with self.lock:
            self.used[model] -= 1
