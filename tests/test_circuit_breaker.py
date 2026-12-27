import unittest
import time
from circuit_breaker import (
    AgentCircuitBreaker,
    CircuitState,
    CircuitTrippedException,
    BudgetExhaustedException,
)

class TestAgentCircuitBreaker(unittest.TestCase):
    def test_normal_execution(self):
        cb = AgentCircuitBreaker("test-service", failure_threshold=3, recovery_timeout_sec=1.0)
        res = cb.execute(lambda x, y: x + y, 2, 3, estimated_cost_usd=0.01)
        self.assertEqual(res, 5)
        self.assertEqual(cb.state, CircuitState.CLOSED)
        self.assertAlmostEqual(cb.accumulated_cost_usd, 0.01)

    def test_trips_on_consecutive_failures(self):
        cb = AgentCircuitBreaker("failing-service", failure_threshold=2, recovery_timeout_sec=0.5)
        
        def fail():
            raise RuntimeError("upstream timeout")

        with self.assertRaises(RuntimeError):
            cb.execute(fail)
        self.assertEqual(cb.state, CircuitState.CLOSED)

        with self.assertRaises(RuntimeError):
            cb.execute(fail)
        self.assertEqual(cb.state, CircuitState.OPEN)

        # Subsequent call blocked without executing fail()
        with self.assertRaises(CircuitTrippedException) as cm:
            cb.execute(fail)
        self.assertGreater(cm.exception.retry_after, 0.0)

    def test_half_open_recovery(self):
        cb = AgentCircuitBreaker("recovery-service", failure_threshold=1, recovery_timeout_sec=0.1)
        with self.assertRaises(Exception):
            cb.execute(lambda: 1 / 0)
        self.assertEqual(cb.state, CircuitState.OPEN)

        time.sleep(0.12)
        # First success moves to HALF_OPEN
        res1 = cb.execute(lambda: "ok1")
        self.assertEqual(res1, "ok1")
        self.assertEqual(cb.state, CircuitState.HALF_OPEN)

        # Second success restores to CLOSED
        res2 = cb.execute(lambda: "ok2")
        self.assertEqual(res2, "ok2")
        self.assertEqual(cb.state, CircuitState.CLOSED)

    def test_budget_exhaustion(self):
        cb = AgentCircuitBreaker("cost-guard", max_cost_budget_usd=0.05)
        cb.execute(lambda: "cheap", estimated_cost_usd=0.02)
        self.assertEqual(cb.state, CircuitState.CLOSED)

        # Second call exceeds budget
        with self.assertRaises(BudgetExhaustedException):
            cb.execute(lambda: "expensive", estimated_cost_usd=0.04)
        self.assertEqual(cb.state, CircuitState.OPEN)

        # Third call immediately blocked by budget guard
        with self.assertRaises(BudgetExhaustedException):
            cb.execute(lambda: "blocked")

    def test_window_rate_limiting(self):
        cb = AgentCircuitBreaker("rate-limit-guard", max_retries_per_window=3, window_sec=1.0)
        cb.execute(lambda: 1)
        cb.execute(lambda: 2)
        cb.execute(lambda: 3)
        with self.assertRaises(CircuitTrippedException):
            cb.execute(lambda: 4)

if __name__ == "__main__":
    unittest.main()
