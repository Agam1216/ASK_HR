# ADR-003: In-memory sessions, single worker

**Status:** Accepted · **Date:** 2026-12-03

## Context
Multi-turn slot filling and confirmations need state per `session_id`. The contract allows any architecture but the system must start from a clean clone with `docker compose up --build` and nothing external.

## Decision
Sessions live in a process-local dict (TTL 30 min idle, max 10 000, LRU eviction) with a per-session `asyncio.Lock`. Uvicorn runs one worker. A session is bound to the `employee_id` that opened it; a different employee on the same `session_id` gets a fresh state.

## Consequences
- Zero dependencies; simple. A restart drops in-flight drafts (no write is lost: writes are synchronous).
- Horizontal scaling needs a shared store (Redis) — the `SessionStore` interface isolates this change. Listed in runbook "known limitations".
