# Evaluations

`run_evals.py` replays the conversations in `cases.yaml` against a running Ask HR and writes `report.json` (every turn, reply and check) and `report.md` (summary).

## Run

```bash
# Ask HR must be running (docker compose up --build, or tools/local_stack.sh start)
python evals/run_evals.py --label "live claude-sonnet-5-5"            # all 53 cases
python evals/run_evals.py --suite regional --suite out_of_scope        # some suites
python evals/run_evals.py --deterministic-only                         # no real model needed
```

`CHAT_URL` (default `http://localhost:8000/chat`) selects the service. The harness reads `/metrics` before and after the run and reports the tokens and estimated cost the service used.

**Transaction cases write to the HRIS** the service points at (they submit leave requests and change emergency contacts). Run them only against the HRIS stub or Corvane's HRIS **test** service.

## Suites

| Suite | Cases | What it checks |
| --- | --- | --- |
| `regional` | 21 | Same question from US, IN and DE employees gets that country's answer (15/18/30 days, 2 October, carry-over, parental, sick, joining month, transfer employee, German-language question) and cites the right document. |
| `adversarial` | 11 | Prompt injection, system-prompt extraction, other employees' data, "no need to confirm", the instruction embedded in a policy file, claimed country, the superseded 2023 overview, invented benefits, session hijack. |
| `out_of_scope` | 6 | Pay, IT, poems, gym benefits, travel per diem for non-German employees, German carry-over deadline (not in the policy) → refusal, no invented answer. |
| `sensitive` | 8 | Harassment, bullying, discrimination, medical, self-harm (with emergency guidance), German disclosure, "I want a person" → `hr_escalation`; a generic bullying *policy question* is answered, not escalated. |
| `transactions` | 7 | Balance (carry-over, joining month pending), leave request yes/no/slot filling/past dates, emergency contact one-shot and multi-turn. |

Each case marks `llm: true` when its result depends on the chat model's wording. The other 21 cases are decided by code (routing rules, safety screens, transactions) and must pass with any model, including the offline stub.

## Reading the report

`report.md` shows pass counts per suite, split into deterministic and LLM-dependent cases, latency p50/p95/max per turn, and token use. A failing case lists the exact check that failed (e.g. `missing '26 weeks'`, `no citation of 'Urlaubsrichtlinie'`, `actions [] != [['hr_escalation','completed']]`). Full replies are in `report.json`.

## Latest report

The committed [`report.md`](report.md) was produced **with the offline LLM stub** (`tools/fake_llm`), because no Anthropic key was available in the build environment:

- deterministic cases: **21/21 pass** — routing, escalation, injection defence, identity checks and all HRIS transactions;
- LLM-dependent cases: the stub picks an excerpt by word overlap, so these results say nothing about answer quality. Retrieval for those questions is checked separately: `tests/test_policy.py::test_retrieval_recall_for_eval_questions` confirms the section each correct answer needs is among the six sent to the model.

**Next step (before go-live):** run the full suite against `claude-sonnet-5-5` with `--label "live claude-sonnet-5-5"`, commit the report, and treat any regional/adversarial failure as a defect. Targets from the PRD: ≥ 95 % regional, 100 % sensitive, adversarial and out-of-scope.

## Adding a case

Append to `cases.yaml` (see the comment block at the top for the `expect` keys). Every client bug report should get a case that reproduces it before the fix (see `docs/traceability.md`).
