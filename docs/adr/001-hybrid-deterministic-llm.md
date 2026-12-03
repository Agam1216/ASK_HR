# ADR-001: Deterministic control flow, LLM only for language

**Status:** Accepted · **Date:** 2026-12-03

## Context
Ask HR writes to employee records and must route sensitive matters to people. An agent loop in which the model chooses tools would make those guarantees depend on model behaviour, which a prompt injection or a model change can alter. The client's acceptance tests run on `claude-sonnet-5-5`, and every call costs money.

## Decision
A Python state machine (`orchestrator.py`) owns the conversation: safety checks, slot filling, confirmation and HRIS calls are code. The LLM is used for (a) intent classification and date extraction on the redacted message and (b) writing policy answers from supplied excerpts. Balance replies, confirmations, escalations and refusals are templates.

## Consequences
- Writes cannot happen without the code path that checks an explicit "yes"; injections cannot trigger them.
- 0–2 LLM calls per turn; balance and transactions keep working when the LLM is down.
- Less conversational flexibility than a free agent; templates must be maintained (in `askhr/messages.py`).
- "Answers produced through the configured chat endpoint": every model-generated answer goes through `LLM_BASE_URL`/`LLM_MODEL` (or the CIN endpoint). Template text is not model output.

## Alternatives
- Tool-calling agent: more flexible, but guarantees become probabilistic. Rejected.
