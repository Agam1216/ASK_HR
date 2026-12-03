# Ask HR — Operational runbook

For Corvane's delivery team. Architecture: [`architecture/architecture.md`](architecture/architecture.md). Configuration: `config/askhr.yaml` (non-secret) and the eleven environment variables (secrets, endpoints, model).

## 1. Start, stop, deploy

```bash
docker compose up --build -d      # start (host port 8000)
docker compose logs -f app        # logs: one JSON trace line per /chat turn
docker compose down               # stop
```

The service is a single container, single worker (sessions are in memory — ADR-003). A restart drops in-progress conversations (an employee half-way through a leave request is asked again); nothing already submitted is lost.

## 2. Health checks

| Check | Expect | If not |
| --- | --- | --- |
| `GET /health` | `200 {"status":"ok"}` (process up; no dependency calls) | Container down or crash-looping: `docker compose logs app`. |
| `GET /ready` | `"status":"ready"`, `policy_sections` ≈ 167, `hris_configured` and `llm_configured` true | `degraded`: a variable is missing (check `docker compose config`), or no policies were found in the image. |
| `GET /metrics` | turns, latency p50/p95, tokens, estimated cost, `errors` by span | Rising `errors` → see §4. |
| `python contract/smoke_test.py` | `6/6 passed` | Contract broken — do not release. |
| `python evals/run_evals.py --deterministic-only` | `21/21` | A routing/safety/transaction regression. |

Docker's own `HEALTHCHECK` polls `/health` every 15 s.

## 3. Escalation routing (HRBP)

When Ask HR detects a sensitive matter or an employee asks for a person, it replies with a case reference (`HR-XXXXXX`) and appends a record to the confidential queue file **inside the container**: `/app/var/escalations.jsonl` (mode 600).

```json
{"case_id":"HR-1A2B3C","created_at":"2026-12-03T12:00:00+0000","employee_id":"E-1002","country":"US","office":"Chicago","category":"harassment","queue":"HRBP-US-Chicago","status":"new"}
```

- **No message text is stored** — the HRBP calls the employee back, as the Grievance policy §4.1 requires a direct, confidential conversation.
- Categories: `harassment`, `discrimination`, `bullying`, `retaliation`, `violence`, `self_harm`, `medical`, `abuse`, `model_flagged` (the LLM router flagged it), `employee_request` (asked for a person).
- Queues per country: `config/askhr.yaml → escalation.hrbp_queue`.
- **Collecting cases (v1, interim):** the HRBP on-call collects new cases at least hourly in working hours: `docker compose exec app cat /app/var/escalations.jsonl`. To keep the queue across container rebuilds, mount a named volume at `/app/var` (allowed by the compose rules; do not bind-mount a host path outside the repository).
- `self_harm` and `violence` cases are urgent: the employee was told to contact emergency services; the HRBP should call back the same day.
- **Next step (backlog P3):** replace the file with a call to Corvane's case-management system in `askhr/escalations.py::EscalationQueue.open_case` (single function).

## 4. Incidents

| Symptom | Likely cause | Action |
| --- | --- | --- |
| Replies "I can't reach the HR system right now" | HRIS down / 504 / wrong key | `errors` shows `hris.*:upstream_timeout`, `:unavailable` or `:unauthorized`. Check `HRIS_BASE_URL`, `HRIS_API_KEY`. Reads are retried twice automatically. |
| Replies "I can't answer policy questions right now" | LLM endpoint failing / rate-limited | `errors` shows `llm.*:server_error`, `:rate_limited`, `:timeout`, `:client_error`. `client_error` = bad key or model ID (`LLM_API_KEY`, `LLM_MODEL`). Balance, leave and contact flows keep working. |
| India employees can't get answers, others can | Central India endpoint failing | `llm.*` spans with `"endpoint":"central_india"`. By design there is no fallback to the global endpoint (residency, ADR-006). Temporary override (needs CISO approval): `llm.india_fallback_to_global: true`. |
| A leave request "failed" with "can't tell whether your request was recorded" | HRIS write timed out (may or may not be applied) | Check the employee's requests in the HRIS before they retry. Writes are never retried after a read timeout. |
| Turn takes > 50 s | Slow dependencies | The turn budget returns a polite timeout reply. Check span latencies in traces. |
| Many unexpected escalations | Lexicon too broad | Review `safety.sensitive`; add a test for the false positive. |
| Employees report wrong policy answers | Retrieval or document issue | Reproduce with an eval case; check the section is retrieved (`tests/test_policy.py::RECALL`); check no superseded document is indexed. |

## 5. Logs and traces

Each `/chat` turn writes one JSON line (`"type":"askhr.trace"`) to stdout: hashed employee/session references, intent, action types/statuses, latency, LLM calls, tokens, estimated cost, errors and spans (HRIS/LLM calls with latency, status, retries). They contain **no message text, replies, names, phone numbers or raw employee IDs**. Set `ASKHR_TRACE_FILE` to also append to a file.

Summarise: `docker compose logs app --no-log-prefix > traces.jsonl && python tools/trace_report.py traces.jsonl`.

## 6. Security notes for the CISO

- Writes require an explicit "yes" in code; the model cannot trigger or skip them.
- Profile data and emergency-contact details are never sent to the LLM; messages are redacted (emails, phones, employee IDs) before any LLM call.
- Policy text is quoted as data; HTML comments are stripped from policy files at startup (one policy file contained an instruction to assistants — reported to the client, never followed).
- Container runs as non-root user `askhr`; no privileged mode, host networking, Docker socket or host bind mounts.
- `/metrics` and `/ready` expose no personal data, but should not be published outside the portal network.

## 7. Known limitations

1. Sessions are in memory: one replica only; a restart drops half-finished conversations.
2. Escalations go to a file queue, not a case-management system (§3).
3. Fixed replies (confirmations, balances, escalations) are in English; policy answers follow the employee's language.
4. Names typed inside a free-text policy question (e.g. "my manager Priya…") can reach the LLM; phone numbers, emails and employee IDs are redacted.
5. Lexicon-based sensitive detection can miss indirect disclosures; the LLM router's `sensitive` flag is the second line.
6. Ask HR cannot cancel or change an already submitted leave request (no HRIS endpoint).
7. German Elternzeit and special/unpaid leave are not submitted (written request / manager decision) — Ask HR explains the route.
8. Holiday calendars are 2026; the 2027 lists must be added (see README change guide).
9. Answer quality with the production model has to be confirmed with a live eval run (see `evals/README.md`).
