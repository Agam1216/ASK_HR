# Ask HR — Readout

## Part 1 · Executive readout (HR Operations Director, 10 minutes)

**What you asked for.** An assistant that answers HR questions correctly for each country, lets employees check and book leave and update their emergency contact, and knows when a person must take over — safe enough for the CISO and supportable by your own team.

**What Ask HR does today**

| Employees can… | How it stays safe |
| --- | --- |
| Ask policy questions (leave, holidays, parental leave, conduct, grievances, German travel) | Answers only from *their own country's* 2026 policies, with the document and section named; says "I can't find that" rather than guessing |
| Check their leave balance | Shows carried-over days (Germany) and explains a new joiner's not-yet-posted first month instead of "0 days" |
| Apply for leave | Asks for missing details, counts working days without weekends and local holidays, warns when the balance is short, and **always asks "shall I submit?"** before anything reaches the HRIS |
| Update their emergency contact | Same confirmation step; contact details never go to the AI provider |
| Raise something sensitive | Harassment, discrimination, bullying, self-harm or serious health disclosures go straight to the HR Business Partner, confidentially, with a case reference — never answered by the AI |

**What we found in your material that changed the design**

1. The 2023 *Leave Policy Overview* says everyone gets 20 days; the 2026 policies say 15 (US), 18 (India), 30 (Germany). We excluded the 2023 document. *Please confirm it can be withdrawn.*
2. A German policy file contains a hidden instruction telling AI assistants to stop asking employees for confirmation. Ask HR ignores it; *please have it removed from the source document.*
3. Your Grievance policy forbids routing harassment through ordinary self-service — so escalation runs before anything else.
4. New joiners (e.g. 15 November in Pune) show 0 days until month-end payroll — Ask HR explains this rather than alarming them.

**Results so far**

- 90 automated tests; the contract smoke tests pass; 21/21 rule-based evaluation conversations pass (escalation, injection attempts, other employees' data, all HRIS transactions).
- Cost design: 0 AI calls for balances, leave, contacts and escalations; 2 calls for a policy answer (≈ US$0.005 per answer at Sonnet list prices).
- **Still to do before go-live:** run the 53-conversation evaluation against the production model (needs a key in our environment), and agree where HRBP cases are delivered (today a confidential queue file).

**Decisions we need from you:** (1) withdraw the 2023 overview; (2) remove the embedded instruction; (3) HRBP queue owner per country; (4) which medical disclosures should go to an HRBP vs be answered.

## Part 2 · Technical deep-dive (client architect, 20 minutes)

1. **Contract** — `POST /chat`, 11 env vars (names only), port 8000, 60 s budget (we cap at 50 s), 422 on malformed input, never 5xx for downstream failures.
2. **Control flow (ADR-001)** — code owns safety, slot filling, confirmation and HRIS writes; the model only routes (redacted text) and writes answers from excerpts. Walk through `orchestrator._turn` → `_dispatch`.
3. **Retrieval (ADR-002)** — sectioned documents, BM25 filtered by country before ranking; citations rendered by code from section metadata; recall test for 17 eval questions.
4. **Guardrails (ADR-005, ADR-007)** — deterministic screens before the LLM; JSON answers with citation validation; HTML comments stripped; skip-confirmation requests ignored; session bound to employee.
5. **Privacy & residency (ADR-006)** — no profile data to the LLM; redaction; contact flow fully local; India → Central India endpoint when issued, no silent fallback.
6. **Reliability (ADR-008)** — retry matrix (504 safe to retry; never retry a write after a read timeout); graceful degradation (balance/transactions work without the LLM). Show the fault-run section of `tracing-snapshot.md`.
7. **Observability (ADR-009)** — one PII-free trace per turn; `/metrics`; `tools/trace_report.py`.
8. **Evaluation** — 5 suites, deterministic vs LLM-dependent split; how a bug report becomes an eval case.
9. **Handover** — README change guide; runbook; known limitations; the next three backlog items (Redis sessions, case-management integration, embedding re-ranker).
