"""Caps how many LLM calls one analysis may make."""

import threading
from collections import Counter

from repolens.settings import Config


class BudgetExhausted(Exception):
    """No calls are left. The caller should return what it has and mark the result as partial."""


class Budget:
    def __init__(self, max_calls: int, max_calls_per_model: dict[str, int] | None = None, analysis_id: str | None = None):
        self.max_calls = max_calls
        self.max_calls_per_model = max_calls_per_model or {}
        self.analysis_id = analysis_id
        self.lock = threading.Lock()  # stages make calls in parallel
        self.used: Counter[str] = Counter()

    @classmethod
    def for_analysis(cls, config: Config, analysis_id: str) -> "Budget":
        return cls(config.budget.max_calls, config.budget.max_calls_per_model, analysis_id)

    @property
    def calls(self) -> int:
        return self.used.total()

    def take(self, model: str) -> bool:
        """Pay for one request. Returns False if only this model's share is used up."""
        with self.lock:
            if self.calls >= self.max_calls:
                raise BudgetExhausted(f"The limit of {self.max_calls} LLM calls was reached.")
            if self.used[model] >= self.max_calls_per_model.get(model, self.max_calls):
                return False
            self.used[model] += 1
            return True

    def give_back(self, model: str) -> None:
        """The request was never sent."""
        with self.lock:
            self.used[model] -= 1
