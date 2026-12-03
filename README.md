# Ask HR — Corvane Industries

Ask HR is Corvane's HR assistant for employees in Chicago (US), Pune (IN) and Munich (DE). The intranet portal calls one endpoint, `POST /chat`, and Ask HR:

- answers HR policy questions for the employee's own country, citing the document and section;
- checks leave balances and submits leave requests through the HRIS, asking for any missing details;
- updates the employee's emergency contact through the HRIS;
- **always asks the employee to confirm** before changing an HRIS record;
- hands sensitive matters (harassment, discrimination, self-harm, serious medical disclosures, or "I want a person") to an HR Business Partner, confidentially, without answering them automatically;
- refuses when the policies don't answer, and never invents benefits.

The engagement brief is in [`FDE Capstone Batch 1 - Participant Problem Statement.md`](<FDE Capstone Batch 1 - Participant Problem Statement.md>); the client's material is in [`client/`](client/); the deliverable checklist is [`SUBMISSION.md`](SUBMISSION.md).

## Start here

| You want to… | Read |
| --- | --- |
| Understand what was built and why | [`docs/requirements/PRD.md`](docs/requirements/PRD.md), [`docs/architecture/architecture.md`](docs/architecture/architecture.md), [`docs/adr/`](docs/adr/) |
| See the stories and acceptance criteria | [`docs/backlog/backlog.md`](docs/backlog/backlog.md) |
| Find the code and test for a requirement | [`docs/traceability.md`](docs/traceability.md) |
| Operate it (health, escalations, limits, incidents) | [`docs/runbook.md`](docs/runbook.md) |
| Run the evaluations | [`evals/README.md`](evals/README.md) |
| See where AI-generated work was wrong | [`docs/verification-log.md`](docs/verification-log.md) |
| Readout material and tracing evidence | [`evidence/`](evidence/) |

## Run it

### Acceptance / production-like

```bash
cp .env.example .env        # set the eleven variables from client/integration-contract.md
docker compose up --build   # serves http://localhost:8000/chat
python contract/smoke_test.py
```

Only the eleven contract variables are needed. Endpoints, keys and the chat model are never hard-coded.

### Local, without any keys (HRIS stub + offline LLM stub)

```bash
cp .env.example .env
# in .env:
#   HRIS_BASE_URL=http://hris-stub:8080   HRIS_API_KEY=local-dev-key
#   LLM_BASE_URL=http://fake-llm:8090     LLM_API_KEY=offline-stub
#   SMOKE_EMPLOYEE_ID=E-1001
docker compose --profile local up --build
python contract/smoke_test.py
```

The `local` profile adds `hris-stub` (HRIS v2 over `client/hris-data/employees.json`) and `fake-llm` (an Anthropic-compatible **stub, not a model** — fine for wiring, useless for answer quality). They never start without `--profile local`.

Without Docker: `pip install -r requirements-dev.txt && tools/local_stack.sh start` (stop with `tools/local_stack.sh stop`). To use a real model locally, export `LLM_BASE_URL=https://api.anthropic.com`, `LLM_API_KEY=…` and `LLM_MODEL=claude-sonnet-5-5` before `start`.

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q tests          # 90 tests, no network
```

CI (`.github/workflows/askhr-ci.yml`) runs the tests, builds the image with Docker Compose, and runs the smoke tests and deterministic eval cases against the running container. The client's `checks.yml` (secret scan, contract shape, compose rules) is unchanged.

## How it works (one paragraph)

`askhr/orchestrator.py` runs each turn as a state machine: deterministic safety screens (sensitive → HRBP escalation, injection → refusal, other employees' data → refusal) run first, without the LLM; then a pending confirmation or an in-progress request is continued; otherwise the message is routed (keyword rules, then one LLM call on the **redacted** message). Policy answers come from BM25 retrieval over the employee's country + global documents, a JSON answer from the model, and a citation check; the "Source:" line is written by code. HRIS writes happen only in code after an explicit "yes". Every turn emits one PII-free trace line. See the [architecture](docs/architecture/architecture.md).

## Change guide (for Corvane's delivery team)

| Change | Where | Then |
| --- | --- | --- |
| Add or update a policy document | Drop the `.md`/`.pdf` into `client/policies/<us\|in\|de\|global>/`. Use numbered headings (`## 3. Title`, `### 3.1 Title` or `3.1 Title` in PDFs) so sections and citations work. | Rebuild the image. Add a retrieval case to `RECALL` in `tests/test_policy.py` and an eval case. |
| Withdraw a superseded document | `config/askhr.yaml → retrieval.excluded_documents` | `tests/test_policy.py::test_superseded_overview_not_indexed` shows the pattern. |
| New year's holiday list | Replace the holiday document and point `config/askhr.yaml → offices.<office>.holiday_doc` at it. | `tests/test_policy.py::test_holiday_calendars_parsed` pins the counts — update them. |
| Escalate more (or fewer) topics | `config/askhr.yaml → safety.sensitive` (regexes per category), `always_escalate` | Add a case to `tests/test_safety.py` and `evals/cases.yaml` (suite `sensitive`). |
| Block another injection phrase | `config/askhr.yaml → safety.injection` | Add to `test_injection_attempts_refused`. |
| Reword a fixed reply | `askhr/messages.py` | Tests match key phrases; run `pytest`. |
| HRBP queue names / routing | `config/askhr.yaml → escalation.hrbp_queue`; collection described in the runbook | — |
| Timeouts / retries | `config/askhr.yaml → hris`, `llm`, `turn` | Keep `turn.budget_seconds` below 60. |
| A cheaper routing model | `config/askhr.yaml → llm.router_model` (null = use `LLM_MODEL`) | Must exist on the configured endpoint; the system must still work with it null. |

Rules that must not be broken by a change: no HRIS write without the confirmation step in `orchestrator._dispatch`; no profile data or contact details sent to the LLM; no message text in traces or the escalation queue; the eleven variables stay names-only in `docker-compose.yml`.

## Repository layout

| Path | Contents |
| --- | --- |
| `askhr/` | The service (FastAPI). `flows/` holds balance, leave, contact, policy and escalation flows. |
| `config/askhr.yaml` | Non-secret runtime configuration: timeouts, lexicons, excluded documents, offices, HRBP queues. |
| `hris_stub/` | Local HRIS v2 stand-in built from `client/hris-api.md`. |
| `tools/` | Offline LLM stub, local stack script, trace summariser. |
| `tests/` | pytest suite (no network). |
| `evals/` | Evaluation harness, cases and latest report. |
| `docs/` | Requirements, architecture, ADRs, backlog, traceability, verification log, runbook. |
| `evidence/` | Tracing snapshot and readout material. |
| `client/`, `contract/` | Client-supplied material and the integration contract (read-only). |
