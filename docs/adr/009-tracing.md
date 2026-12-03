# ADR-009: Built-in PII-free JSON tracing, optional exporters

**Status:** Accepted · **Date:** 2026-12-03

## Context
We need end-to-end request traces with latency, token usage and errors; tracing must be optional and must not leak PII.

## Decision
`tracing.py` builds one trace per turn with spans for every HRIS and LLM call (name, latency, status, retries, tokens, error class) and writes it as a JSON line to stdout (and to `ASKHR_TRACE_FILE` if set). `/metrics` returns aggregates (turn count, p50/p95 latency, tokens, errors by class, estimated cost). LangSmith/Arize can be added as an exporter of the same span objects; none is required to run.

## Consequences
No vendor dependency or key needed at acceptance. A snapshot of real traces lives in `evidence/`.
