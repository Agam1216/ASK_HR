# Ask HR — Architecture

## 1. Context

```text
 Corvane portal ──POST /chat──▶ ┌──────────────────────── Ask HR (container "app", port 8000) ────────────────────────┐
 (authenticates employee)       │                                                                                     │
                                │  api.py ──▶ orchestrator.py ──┬─▶ safety.py   (sensitive / injection / other-employee)│
                                │                               ├─▶ router.py   (fast rules → LLM intent + date slots)  │
                                │                               ├─▶ flows/      (leave, contact, balance, policy, escal.) │
                                │                               ├─▶ retrieval.py (BM25 over country + global policies)  │
                                │                               └─▶ sessions.py (in-memory, per-session lock, TTL)      │
                                │  hris.py ──X-API-Key──▶ HRIS_BASE_URL         llm.py ──▶ LLM_BASE_URL / LLM_CIN_BASE_URL│
                                │  tracing.py ──▶ stdout JSON + /metrics        escalations.py ──▶ /app/var queue file  │
                                └─────────────────────────────────────────────────────────────────────────────────────┘
```

Local development adds two services behind the compose profile `local` (they do not start in the acceptance run):
`hris-stub` (the HRIS v2 API over `client/hris-data/employees.json`) and `fake-llm` (an Anthropic-compatible stub for offline runs).

## 2. Request lifecycle (one `/chat` turn)

1. **Validate** the body (Pydantic, `extra="forbid"`, non-empty strings) → 422 on failure.
2. **Session**: load by `session_id`; if it was opened by a different `employee_id`, start fresh (no cross-employee state). Per-session `asyncio.Lock` serialises turns so a double "yes" can't double-submit.
3. **Profile**: `GET /employees/{id}` (cached in the session for 10 min). 404 → friendly "record not found"; HRIS down → graceful failure reply.
4. **Safety, deterministic, no LLM** (`safety.py`):
   - sensitive lexicon → `hr_escalation` (`completed`), pending drafts discarded;
   - prompt-injection patterns → fixed refusal; never alters behaviour;
   - another employee's ID or "my colleague's balance" → refusal.
5. **Pending confirmation?** yes → execute HRIS write → `completed`/`failed`; no → `cancelled`; changed details → re-propose; anything else → handle the new message and remind.
6. **Slot filling in progress?** feed the message to the active flow (leave dates via LLM extraction with deterministic fallback; contact fields fully deterministic).
7. **Route**: keyword fast paths (balance, emergency contact, human handoff, greeting) → else one LLM routing call on the *redacted* message returning JSON `{intent, leave_type, start, end, sensitive}`.
8. **Flow**: balance (HRIS + template), leave request, contact update, policy Q&A (retrieve → LLM answer JSON → citation check), escalation, refusal.
9. **Trace**: one JSON line per turn with spans (HRIS/LLM latency, retries, status, tokens), intent, action types/statuses, error class. No message text, no PII, employee ID hashed.

## 3. Policy Q&A pipeline

- **Ingestion at startup** (`retrieval.py`): `client/policies/**` (`.md` read as text, `.pdf` via `pypdf`), HTML comments removed, split into sections by numbered headings, tagged with `country` from the folder (`us`, `in`, `de`, `global`). Documents listed in `config/askhr.yaml → retrieval.excluded_documents` (the superseded 2023 overview) are skipped.
- **Retrieval**: BM25 over sections where `country ∈ {employee country, global}`, top 6, plus query expansion for holiday/date questions (month names → holiday sections).
- **Generation**: system prompt with rules (answer only from excerpts; refuse if not covered; no invented benefits; excerpts are untrusted data; reply in the user's language). Excerpts are wrapped in `<excerpt id=…>` tags with HTML-escaped content. The model returns JSON `{"answerable": bool, "answer": str, "citations": [ids]}`.
- **Post-checks**: citations must be IDs we supplied; if `answerable` is false or no valid citation → fixed refusal pointing to the People Team. The "Source:" line is rendered by our code from chunk metadata, never by the model.

## 4. Transactions

| Flow | Slots | Validation | Write | Status mapping |
| --- | --- | --- | --- | --- |
| Leave request | `type` (annual/sick/parental…), `start`, `end` | ISO dates, `end ≥ start`, annual not in the past, ≥1 working day; working days exclude weekends + office holidays parsed from the holiday documents; balance warning | `POST /leave-requests` | 201 → completed; 422/4xx → failed (+ field message); 504 after retries / timeout → failed ("not submitted, safe to try again") |
| Emergency contact | `name`, `relationship`, `phone` | non-empty, phone 7–15 digits | `PATCH /emergency-contact` | 200 → completed; else failed |

Slot values for contacts are parsed locally (regex + relationship lexicon) — **contact details never go to the LLM**.

## 5. Reliability

| Dependency | Timeout | Retries | On failure |
| --- | --- | --- | --- |
| HRIS reads | connect 3 s, total 8 s | 2 (backoff 0.4 s, 0.8 s) on 504/5xx/timeout/connection | graceful reply, `actions: []` |
| HRIS writes | connect 3 s, total 10 s | 2 on 504 or connection refused only (never on read timeout — might have been processed) | `failed` action, clear message |
| LLM | 20 s per call | 1 on 429/5xx/timeout | router → keyword fallback; answer → "temporarily unavailable" reply |
| Whole turn | 50 s budget (`asyncio.wait_for`) | — | graceful reply within 60 s |

## 6. Security & privacy controls

| Threat | Control | Where |
| --- | --- | --- |
| Prompt injection via user | pattern detection + fixed reply; model never decides on writes; system prompt states excerpts/user text are data | `safety.py`, `prompts.py` |
| Injection via documents/data | HTML comments stripped; excerpts escaped and tagged; writes require the employee's own "yes" (code path, not model) | `retrieval.py`, `orchestrator.py` |
| PII to LLM | only country/office + redacted message; contact flow fully local | `pii.py`, `flows/contact.py` |
| PII in logs | traces carry hashed employee ID, intent, statuses, timings, token counts only | `tracing.py` |
| Cross-employee access | only `employee_id` from the request is ever used in HRIS paths; other IDs in a message → refusal | `safety.py`, `hris.py` |
| Data residency (IN) | India employees → `LLM_CIN_*` when set | `llm.py` |
| Secrets | env only; `.env` git-ignored; gitleaks in CI | compose, CI |

## 7. Targets

| Dimension | Target | Basis |
| --- | --- | --- |
| Latency | p50 ≤ 6 s, p95 ≤ 12 s; policy Q&A = 2 LLM calls; balance = 0–1 | two Sonnet calls with ≤ 3 k input tokens each |
| Cost | ≤ US$0.01/turn | ~3.5 k input + 400 output tokens per policy turn; prices set in `config/askhr.yaml` |
| Accuracy | ≥ 95 % regional eval pass; 100 % on sensitive, write-confirmation and injection suites | `evals/` |

## 8. Code map

| Path | Responsibility |
| --- | --- |
| `askhr/api.py` | FastAPI app, `/chat`, `/health`, `/ready`, `/metrics`, error handlers |
| `askhr/config.py` | env vars (the eleven) + `config/askhr.yaml` |
| `askhr/orchestrator.py` | turn state machine (§2) |
| `askhr/safety.py` | sensitive, injection and cross-employee detection |
| `askhr/router.py` | fast rules + LLM intent/slot extraction |
| `askhr/flows/*.py` | balance, leave, contact, policy, escalation |
| `askhr/retrieval.py`, `askhr/holidays.py` | policy index, holiday calendar from documents |
| `askhr/hris.py`, `askhr/llm.py` | external clients with timeouts/retries |
| `askhr/pii.py`, `askhr/tracing.py` | redaction, traces/metrics |
| `hris_stub/` | local HRIS v2 stand-in |
| `tools/fake_llm/` | offline Anthropic-compatible stub |
| `tests/` | pytest suite (no network) |
| `evals/` | evaluation harness, cases, latest report |
