# ADR-006: PII minimisation to the LLM; Central India routing

**Status:** Accepted · **Date:** 2026-12-03

## Context
Disqualifying failure: employee personal data reaching logs, traces or the LLM provider after the client has prohibited it. We assume (A3) the CISO prohibits it and design to that from day one. The contract also provides a Central India endpoint.

## Decision
- The LLM never receives profile fields (name, email, manager, emergency contact, join date). It receives only country and office, the redacted message, and policy excerpts.
- `pii.redact()` replaces emails, phone numbers, employee IDs and long digit runs with placeholders before any LLM call; recent history is stored redacted.
- Emergency-contact flows never call the LLM: slots are parsed locally.
- Sensitive disclosures are detected locally and never sent to the LLM.
- Traces/logs: hashed employee ID (salted SHA-256, first 12 hex), no message or reply text.
- If the employee's HRIS country is `IN` and `LLM_CIN_BASE_URL` and `LLM_CIN_API_KEY` are both set, all LLM calls for that turn go to the CIN endpoint (no fallback to the global endpoint, configurable in `config/askhr.yaml → llm.india_residency`). With them empty, the global endpoint is used.

## Consequences
Names typed by the user in free text (e.g. "my manager Priya") can still reach the model inside a policy question; documented as a known limitation, with an optional name-redaction list hook.
