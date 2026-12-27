"""
agent_circuit_breaker - Deterministic Circuit-Breaker & Exponential Retry Guard for AI Agents.
Prevents infinite retry loops, runaway API token bills, and domain reputation exhaustion.
Grounded in real production postmortems (r/AI_Agents/1yptbzw, r/AI_Agents/1ypa8kn).
"""

from enum import Enum
import time
from typing import Any, Callable, Dict, Optional, TypeVar

T = TypeVar("T")

class CircuitState(str, Enum):
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Tripped, requests blocked
    HALF_OPEN = "half_open" # Testing recovery

class CircuitTrippedException(Exception):
    def __init__(self, message: str, retry_after: float):
        super().__init__(message)
        self.retry_after = retry_after

class BudgetExhaustedException(Exception):
    def __init__(self, message: str, budget_used: float, budget_limit: float):
        super().__init__(message)
        self.budget_used = budget_used
        self.budget_limit = budget_limit

class AgentCircuitBreaker:
    def __init__(
        self,
        name: str,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 30.0,
        max_cost_budget_usd: float = 5.0,
        max_retries_per_window: int = 5,
        window_sec: float = 60.0,
    ):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_sec = recovery_timeout_sec
        self.max_cost_budget_usd = max_cost_budget_usd
        self.max_retries_per_window = max_retries_per_window
        self.window_sec = window_sec

        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.consecutive_successes = 0
        self.last_failure_time = 0.0
        self.accumulated_cost_usd = 0.0
        self.recent_attempts: list[float] = []

    def _purge_old_attempts(self, now: float):
        cutoff = now - self.window_sec
        self.recent_attempts = [t for t in self.recent_attempts if t >= cutoff]

    def record_cost(self, cost_usd: float):
        self.accumulated_cost_usd += cost_usd
        if self.accumulated_cost_usd > self.max_cost_budget_usd:
            self.state = CircuitState.OPEN
            raise BudgetExhaustedException(
                f"Agent circuit breaker '{self.name}' tripped: Cost budget exceeded (${self.accumulated_cost_usd:.4f} > ${self.max_cost_budget_usd:.4f})",
                self.accumulated_cost_usd,
                self.max_cost_budget_usd,
            )

    def check_can_execute(self, now: Optional[float] = None) -> bool:
        if now is None:
            now = time.time()

        self._purge_old_attempts(now)

        if self.accumulated_cost_usd > self.max_cost_budget_usd:
            raise BudgetExhaustedException(
                f"Agent circuit breaker '{self.name}' is OPEN due to budget exhaustion.",
                self.accumulated_cost_usd,
                self.max_cost_budget_usd,
            )

        if len(self.recent_attempts) >= self.max_retries_per_window:
            retry_after = self.window_sec - (now - self.recent_attempts[0])
            raise CircuitTrippedException(
                f"Agent circuit breaker '{self.name}' rate limit tripped ({len(self.recent_attempts)} attempts in {self.window_sec}s).",
                retry_after=max(0.1, retry_after),
            )

        if self.state == CircuitState.OPEN:
            elapsed = now - self.last_failure_time
            if elapsed >= self.recovery_timeout_sec:
                self.state = CircuitState.HALF_OPEN
            else:
                raise CircuitTrippedException(
                    f"Agent circuit breaker '{self.name}' is OPEN. Cooling down.",
                    retry_after=self.recovery_timeout_sec - elapsed,
                )

        return True

    def record_success(self):
        if self.state == CircuitState.HALF_OPEN:
            self.consecutive_successes += 1
            if self.consecutive_successes >= 2:
                self.state = CircuitState.CLOSED
                self.failure_count = 0
                self.consecutive_successes = 0
        elif self.state == CircuitState.CLOSED:
            self.failure_count = 0

    def record_failure(self, now: Optional[float] = None):
        if now is None:
            now = time.time()
        self.failure_count += 1
        self.last_failure_time = now
        if self.failure_count >= self.failure_threshold or self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN

    def execute(self, func: Callable[..., T], *args: Any, estimated_cost_usd: float = 0.0, **kwargs: Any) -> T:
        now = time.time()
        self.check_can_execute(now)
        self.recent_attempts.append(now)

        try:
            result = func(*args, **kwargs)
            self.record_cost(estimated_cost_usd)
            self.record_success()
            return result
        except Exception as e:
            self.record_failure(now)
            raise e

    def get_metrics(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "accumulated_cost_usd": round(self.accumulated_cost_usd, 5),
            "budget_limit_usd": self.max_cost_budget_usd,
            "active_window_attempts": len(self.recent_attempts),
        }
