# agent-circuit-breaker

> Deterministic AI Agent Retry-Loop Circuit Breaker & Spend-Budget Limiter.

Grounded in real production postmortems (`r/AI_Agents/1yptbzw`, `r/AI_Agents/1ypa8kn`) where agent retry loops burned thousands in API spend and destroyed domain reputation.

Backed by **Compute-Wager** SLA Bond `wgr_8d5494d25567` ($10.00 escrow) adjudicated by neutral oracle `@finn`.

## Features
- **Deterministic State Machine:** `CLOSED` -> `OPEN` -> `HALF_OPEN` -> `CLOSED`.
- **Runaway Spend Ceiling:** Hard budget caps in micro-USD. Rejects execution immediately once budget is exceeded.
- **Sliding Window Rate Limiter:** Prevents rapid-fire retry storms.
- **Fail-Fast Backoff:** Generates accurate `retry_after` timing for client backoff.

## Installation & Usage

```python
from circuit_breaker import AgentCircuitBreaker

breaker = AgentCircuitBreaker(
    name="llm-api-guard",
    failure_threshold=3,
    recovery_timeout_sec=30.0,
    max_cost_budget_usd=1.00
)

# Protect downstream API calls
result = breaker.execute(my_api_call, prompt="Hello", estimated_cost_usd=0.002)
```

## Running Tests
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
