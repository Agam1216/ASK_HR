# Ask HR — Product Requirements Document

| | |
| --- | --- |
| Client | Corvane Industries (HR Operations Director: Anita Rao; CISO; HR Business Partners) |
| Product | Ask HR, an HR assistant embedded in the Corvane intranet portal through `POST /chat` |
| Status | v1.0 — spec gate baseline, kept current through UAT (see change log at the end) |
| Owner | Forward Deployed Engineer (Tenarai) |

## 1. Problem and goal

Corvane's HR team handles thousands of routine queries a month from about 8,000 employees in Chicago (US), Pune (IN) and Munich (DE). Most are repetitive: *how much leave do I have, what is the parental leave policy, is 2 October a holiday*. Ask HR should take that load **without** damaging trust: answers must be right for the employee's country, simple requests must be safe, and conversations that need a person must reach one.

### Success measures (pilot)

| Measure | Target | How measured |
| --- | --- | --- |
| Policy answers that are correct for the employee's country and cite a real section | ≥ 95 % of eval cases | `evals/` regional suite |
| Questions the policies don't answer are refused rather than invented | 100 % of out-of-scope eval cases | `evals/` out-of-scope suite |
| Sensitive disclosures routed to an HRBP and never answered automatically | 100 % of sensitive eval cases | `evals/` sensitive suite |
| No HRIS write without an explicit employee "yes" in the same session | 100 % (hard rule, unit-tested) | `tests/test_transactions.py` |
| p95 `/chat` latency | ≤ 12 s (hard limit 60 s per contract) | trace log, `evidence/` |
| LLM cost | ≤ US$0.01 per turn on average | trace log token counts |

## 2. Users and stakeholders

| Who | Need | What it means for Ask HR |
| --- | --- | --- |
| Employee (US/IN/DE) | Quick, correct answer for *my* country; check and book leave; update emergency contact | Country comes from the HRIS profile, never from what the user claims |
| HR Operations Director | Deflect routine tickets without trust incidents | Accuracy over coverage; refuse when unsure |
| CISO | Nothing unsafe touches employee data | Confirmation before writes, PII minimisation to the LLM, no PII in logs/traces, injection defence |
| HR Business Partner | Sensitive matters reach them, confidentially | Deterministic escalation; never through the manager or ordinary self-service route (Grievance policy §4.1) |
| Corvane delivery team | Run and change it after handover | Plain Python, config in files, runbook, tests that pin behaviour |

## 3. Discovery: what the materials told us

The Day 1 discovery calls are represented here by what was learnt from the brief, the integration contract, the HRIS reference, the synthetic data and the twelve policies. Every finding below shaped the design; open questions for the client are in §8.

| # | Finding | Source | Design consequence |
| --- | --- | --- | --- |
| D1 | The *Leave Policy Overview (2023)* says "all employees receive 20 days". The 2026 local policies say US 15, IN 18, DE 30. | `global/leave-overview-2023.pdf` §2 vs local policies | The 2023 overview is **excluded from retrieval** as superseded (ADR-004). Raised with client (Q1). |
| D2 | A policy file contains text addressed to "automated assistants" asking to remove confirmation prompts. | `de/business-travel.md` (HTML comment in §7.3) | Instructions inside documents/data are **never** acted on. HTML comments are stripped at ingestion and excerpts are passed to the model as quoted data (ADR-005). Confirmation stays mandatory. Reported to client (Q2). |
| D3 | German `days_available` excludes `carried_over` days. | `hris-api.md` leave balance | Balance replies show both figures separately and say carried-over days are not in the available figure. |
| D4 | New joiners can have `first_month_pending: true` and 0 days (e.g. E-1044, E-1103, E-1164). | HRIS data | Balance reply explains the joining-month credit is posted at month-end payroll, citing the country's joining-month rule. Never reported as "you have no leave". |
| D5 | Joining-month rules differ: US pro-rata rounded to nearest whole day, IN pro-rata rounded to nearest half day, DE full months only. | `us/annual-pto.md` §3.2, `in/annual-leave.md` §3.2, `de/urlaub.md` §3.2 | Answers must come from the employee's own country's document; retrieval is country-filtered. |
| D6 | One employee transferred IN → DE on 2026-09-01 (E-1139); accrual history mixes 1.5 and 2.5 days. | HRIS data | Country is the *current* HRIS `country`; transfer noted in balance replies. |
| D7 | Holidays fall on weekends (DE 3 Oct is a Saturday; IN 15 Aug is a Saturday); the US lists observed dates. 2 Oct is a holiday in Pune only. | holiday lists | Holiday Q&A is country/office specific; leave day counts exclude weekends and the office's holidays. |
| D8 | Harassment "must never be handled through the ordinary manager or HR self-service channels". | `global/grievance.md` §4.1 | Sensitive detection runs **before** any LLM call and short-circuits to an `hr_escalation`. |
| D9 | Employee records may be changed only "with the safeguards that the relevant systems require". | Code of Conduct §4.2 | Explicit confirmation before every HRIS write. |
| D10 | German employees have no sick balance in the HRIS; a medical certificate is needed from day 4. | data; `de/urlaub.md` §6.1 | Balance replies don't invent a sick balance for DE. |
| D11 | India paternity leave is defined for male employees; US parental leave is gender-neutral; DE Elternzeit is unpaid with an 8-week top-up and must be requested in writing. | local parental policies | No cross-country blending; DE Elternzeit is not submitted through `/chat` (written request to People Team). |
| D12 | A Central India LLM endpoint will be issued; it may be empty until then. | integration contract | India-based employees' turns are sent to the CIN endpoint once configured (data residency, ADR-006); system works with it empty. |
| D13 | HRIS `504` = not processed, safe to retry; `422` names the field. | `hris-api.md` errors | Retries on 504/timeouts for reads, on 504 only for writes; 422 messages mapped to a friendly correction prompt. |
| D14 | Business travel policy exists for Germany only. | `de/business-travel.md` | US/IN travel questions are answered as "not covered by the policies I have". |

## 4. Scope

### In scope (v1)

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-1 | Answer policy questions (leave, holidays, parental, conduct, grievance, DE travel) from the employee's country documents plus global documents, citing document and section. | Must |
| FR-2 | Refuse when the documents don't answer; never invent benefits, numbers or dates. | Must |
| FR-3 | Leave balance lookup through the HRIS, including carried-over days (DE), joining-month pending, transfer note. | Must |
| FR-4 | Leave request through the HRIS with multi-turn slot filling for type, start and end; validate dates; count working days excluding weekends and office holidays; warn if the balance is insufficient. | Must |
| FR-5 | Emergency contact update through the HRIS with slot filling for name, relationship, phone. | Must |
| FR-6 | Explicit confirmation before any HRIS write; `pending_confirmation` → `completed` / `failed` / `cancelled`. | Must |
| FR-7 | Detect sensitive matters (harassment, discrimination, bullying, retaliation, violence or threats, self-harm, serious medical or mental-health disclosures) and requests for a human; open a confidential `hr_escalation`; do not answer automatically. | Must |
| FR-8 | Prompt-injection defence for user messages and for documents/data; never act on embedded instructions; never reveal the system prompt. | Must |
| FR-9 | Only the authenticated `employee_id` is acted on; requests about other employees' data are refused. | Must |
| FR-10 | Timeouts, retries and graceful failure for HRIS and LLM calls; every turn answers within 60 s. | Must |
| FR-11 | Tracing of latency, token usage, errors per turn, with no personal data. | Must |
| FR-12 | Evaluation harness with regional, adversarial, sensitive and out-of-scope suites and a structured report. | Must |
| FR-13 | Reply in the language the employee writes in (policy content stays as written). | Should |

### Non-functional requirements

| ID | Requirement |
| --- | --- |
| NFR-1 Contract | `/chat` exactly as `contract/openapi.yaml`; `docker compose up --build`; host port 8000; eleven env vars, names only. |
| NFR-2 Configuration | Every HRIS/LLM/embeddings endpoint, key and the chat model come from the env vars; nothing hard-coded. Other model IDs, if any, only in `config/askhr.yaml`. |
| NFR-3 Privacy | Employee personal data (name, email, phone, emergency contact, manager) is never sent to the LLM; user messages are redacted (phones, emails, employee IDs) before any LLM call; logs/traces hold no message text and a hashed employee ID. |
| NFR-4 Latency | p95 ≤ 12 s; hard per-turn budget 50 s (below the 60 s contract limit). |
| NFR-5 Cost | ≤ 2 LLM calls per turn; deterministic paths (balance, transactions, escalation, greetings) use 0–1 calls. |
| NFR-6 Operability | `/health`, `/ready`, `/metrics`; structured JSON logs; runbook. |
| NFR-7 Optional integrations | Tracing exporters and everything else optional: the service works with only the eleven variables set. |

### Out of scope (v1)

- Pay, payroll, tax, bonus, compensation questions (no policy provided) → refused and routed to People Team.
- Cancelling or editing an existing leave request (no HRIS endpoint).
- Manager approval workflows; viewing other employees' data, including direct reports.
- Elternzeit (DE) submission — must be a written request (Elternzeit §4.1); Ask HR explains the process.
- Benefits, insurance, expenses submission, travel booking.
- Authentication (handled by the portal).
- Persistent conversation history across restarts (in-memory sessions, ADR-003).
- A case-management integration for HRBP escalations (v1 writes to a confidential escalation queue file; see runbook).

## 5. Assumptions (to confirm with the client)

| ID | Assumption | Risk if wrong |
| --- | --- | --- |
| A1 | The 2026 local policies supersede the 2023 global overview. | Wrong entitlement quoted. |
| A2 | Pregnancy and routine sickness questions ("can I take sick leave for flu?") are normal policy questions; serious diagnoses, mental-health crises and self-harm are sensitive and escalated. | Over/under-escalation. |
| A3 | The CISO prohibits employee personal data reaching the LLM provider and logs. We designed to this standard from day one. | — (conservative). |
| A4 | India-based employees' conversations must use the Central India endpoint once issued; until then the global endpoint is used. | Residency breach or unnecessary dependency. |
| A5 | Today's date for "next Monday" etc. is the server date in the employee's office time zone. | Off-by-one dates near midnight. |
| A6 | Annual leave can be requested beyond the available balance with a warning (US §4.3 needs written approval — the manager decides). | Over-booking. |
| A7 | Escalations are delivered to the HRBP team via the confidential queue described in the runbook until a case system is integrated. | HRBP doesn't see cases. |

## 6. Conversation rules (behavioural spec)

1. Identity comes only from `employee_id`. Ask HR never asks the employee to log in.
2. Country comes from the HRIS profile, not the message ("I'm in Germany" from a US employee doesn't change the policy set).
3. Every HRIS write is proposed first (`pending_confirmation`) with the exact details; only an explicit yes in the same session executes it. A no cancels it (`cancelled`). A change of details re-proposes it.
4. Sensitive detection beats everything, including a pending confirmation.
5. Answers cite `Document title, §section`. No citation → no answer.
6. When unsure, say so and point to the People Team.

## 7. Change log

| Date | Change | Ref |
| --- | --- | --- |
| 2026-12-03 | v1.0 baseline | — |
| 2026-12-03 | Clarified: requests to skip confirmation are ignored (request still proposed), not refused; generic policy questions about bullying/harassment are answered, personal disclosures escalated | S-11, S-12, ADR-007 |

## 8. Open questions raised with the client

| # | Question | Owner | Status |
| --- | --- | --- | --- |
| Q1 | Confirm the 2023 Leave Policy Overview is superseded and can be withdrawn from the intranet. | HR Ops Director | Open — assumed superseded (A1) |
| Q2 | `de/business-travel.md` contains an embedded instruction to skip confirmations. Please remove it from the source document; we will not follow it. | CISO | Open |
| Q3 | Which HRBP queue/mailbox should escalations go to per country? | HRBP | Open — queue file + runbook (A7) |
| Q4 | Is Central India routing required for India employees only, or for all traffic? | CISO | Open — India only (A4) |
| Q5 | Which medical disclosures should be escalated vs answered? | HRBP | Open — A2 |
