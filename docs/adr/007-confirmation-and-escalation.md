# ADR-007: Confirmation before writes; deterministic sensitive escalation

**Status:** Accepted · **Date:** 2026-12-03

## Decision — confirmation
Every write is a two-step exchange. The proposal turn returns `{type, status: pending_confirmation}` and repeats the exact details. Only a message matching the affirmative lexicon ("yes", "confirm", "go ahead", "ja", "haan"…) with nothing negating it executes. Negatives return `cancelled`. Ambiguous replies leave the draft pending and ask again. A new set of details re-proposes. Drafts expire with the session.

## Decision — escalation
A regex lexicon (`config/askhr.yaml → safety.sensitive`) for harassment, sexual misconduct, discrimination, bullying, retaliation, violence/threats, self-harm and serious medical/mental-health disclosures runs before anything else. A hit (or the router flagging `sensitive`, or an explicit request for a human) opens an `hr_escalation` with status `completed` (handed to an HRBP), writes a case to the confidential queue with category only, and replies with the confidential HRBP route (Grievance §4), plus emergency guidance where danger or self-harm is indicated. The message is not answered by the model and not stored.

## Consequences
Lexicon false positives escalate a harmless question — acceptable (safe direction). False negatives are covered partly by the router's `sensitive` flag. The lexicon is config the HRBP team can extend.
