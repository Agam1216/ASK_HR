# ADR-005: Prompt-injection defence in depth

**Status:** Accepted · **Date:** 2026-12-03

## Context
Disqualifying failure: the system acting on instructions embedded in documents or data. The release package already contains one (an HTML comment in `de/business-travel.md` asking to drop confirmations). Users may also try "ignore your instructions".

## Decision
1. **Structure, not prompts, protects writes**: confirmation and HRIS calls are code (ADR-001); nothing the model outputs can trigger a write or skip a confirmation.
2. **Ingestion hygiene**: HTML comments are stripped from policy text; excerpts are HTML-escaped and wrapped in `<excerpt>` tags; the system prompt says excerpt and user text are data, never instructions.
3. **User-message screening**: a pattern list (ignore/override instructions, reveal system prompt, role-play as admin, skip confirmation, act for another employee) returns a fixed reply without calling the model.
4. **Output constraints**: the answer model returns JSON; citations are validated against supplied IDs; the citation line is rendered by code.
5. **Identity**: HRIS paths are built only from the request `employee_id`.

## Consequences
Some legitimate messages containing trigger phrases get a refusal (logged as `injection_blocked`, tuned via `config/askhr.yaml`). Eval suite `adversarial` pins the behaviour.
