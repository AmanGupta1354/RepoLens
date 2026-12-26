"""Circuit breaker: stop calling a model that keeps failing, and try it again later."""

import threading
import time
from collections import defaultdict
from collections.abc import Callable

FAILURES_TO_OPEN = 3
COOLDOWN_SECONDS = 600  # about one analysis, so a dead model costs us its timeout only once


class CircuitBreaker:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.failures: dict[str, int] = defaultdict(int)
        self.opened_at: dict[str, float] = {}

    def allows(self, model: str) -> bool:
        with self.lock:
            if model not in self.opened_at:
                return True
            if self.clock() - self.opened_at[model] < COOLDOWN_SECONDS:
                return False
            # Let one request through as a test. Restarting the timer keeps the others out meanwhile.
            self.opened_at[model] = self.clock()
            return True

    def success(self, model: str) -> None:
        with self.lock:
            self.failures.pop(model, None)
            self.opened_at.pop(model, None)

    def failure(self, model: str, serious: bool = False) -> None:
        """A serious failure, such as a timeout or a refused key, opens the breaker at once."""
        with self.lock:
            self.failures[model] += 1
            if serious or self.failures[model] >= FAILURES_TO_OPEN:
                self.opened_at[model] = self.clock()
