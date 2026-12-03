# ADR-008: Timeouts, retries and the 60-second budget

**Status:** Accepted · **Date:** 2026-12-03

## Decision
- HRIS reads: 8 s per attempt, up to 2 retries with exponential backoff on 504, 5xx, timeouts and connection errors.
- HRIS writes: retry only on 504 (documented as "not processed, safe to retry") and on connection refused; never on read timeout (the write may have happened) — report `failed` with "check your requests before trying again".
- LLM: 20 s per call, 1 retry on 429/5xx/timeout.
- Whole turn wrapped in a 50 s `asyncio.wait_for`; on expiry the reply is a graceful failure with HTTP 200.
- All failures produce a contract-shaped response; HTTP 5xx is never returned for downstream failures.

## Consequences
Worst case ≈ 2×(20+20) s LLM would exceed the budget, so the turn timer caps it. Values live in `config/askhr.yaml`.
