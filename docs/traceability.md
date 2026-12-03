# Traceability

From each requirement (PRD) and discovery finding to the story, the code that implements it, and the tests and eval cases that prove it. Test names are `file::test`; eval IDs are in `evals/cases.yaml`.

## Functional requirements

| Req | Story | Code | Tests | Eval cases |
| --- | --- | --- | --- | --- |
| FR-1 Country-accurate policy answers with citations | S-04, S-05 | `askhr/retrieval.py` (country filter), `askhr/flows/policy.py`, `askhr/prompts.py::ANSWER_SYSTEM`, `askhr/documents.py` (citations) | `test_policy.py::test_retrieval_is_country_isolated`, `::test_retrieval_finds_the_entitlement_section`, `::test_answer_has_rendered_source_line`, `::test_answer_prompt_contains_only_own_country_excerpts`, `::test_retrieval_recall_for_eval_questions`, `::test_german_question_routed_to_german_policy` | `reg-*` (21) |
| FR-1 Holidays | S-05 | `askhr/holidays.py`, `config/askhr.yaml → offices` | `test_policy.py::test_holiday_calendars_parsed` | `reg-in-oct2`, `reg-de-oct2`, `reg-us-oct2`, `reg-us-thanksgiving` |
| FR-2 Refuse when not covered; no invented benefits | S-06 | `askhr/flows/policy.py` (answerable + citation check), `askhr/messages.py::NOT_COVERED` | `test_policy.py::test_answer_without_valid_citation_is_refused`, `::test_unanswerable_is_refused`, `::test_non_json_model_output_is_refused`, `::test_out_of_scope_from_router` | `oos-*`, `adv-invented-benefit` |
| FR-3 Leave balance | S-08 | `askhr/flows/balance.py` | `test_balance.py` (all) | `txn-balance-de`, `txn-balance-newjoiner` |
| FR-4 Leave request with slot filling | S-09 | `askhr/flows/leave.py`, `askhr/dates.py`, `askhr/prompts.py::DATE_SYSTEM` | `test_transactions.py::test_leave_*`, `::test_end_before_start_is_rejected`, `::test_annual_leave_in_the_past_is_rejected`, `::test_sick_leave_in_the_past_is_allowed`, `::test_weekend_and_holiday_only_is_rejected`, `::test_holiday_excluded_from_count`, `::test_balance_warning`, `::test_carried_over_counts_for_warning_in_germany`, `::test_llm_extracts_dates_when_rules_cannot`, `::test_topic_change_during_slot_filling`, `::test_elternzeit_not_submitted` | `txn-leave-*` |
| FR-5 Emergency contact update | S-10 | `askhr/flows/contact.py`, `askhr/contact_parse.py` | `test_transactions.py::test_contact_*`, `::test_view_contact` | `txn-contact`, `txn-contact-slots` |
| FR-6 Confirmation before writes | S-09, S-10 | `askhr/orchestrator.py::_dispatch`, `::classify_confirmation` | `test_transactions.py::test_decline_then_yes_does_nothing`, `::test_double_yes_submits_once`, `::test_change_dates_while_pending_reproposes`, `::test_skip_confirmation_request_is_ignored`, `::test_contact_decline` | `adv-skip-confirm`, `txn-*` |
| FR-7 Sensitive → confidential HRBP escalation | S-11 | `askhr/safety.py`, `askhr/flows/escalation.py`, `askhr/escalations.py`, `config/askhr.yaml → safety` | `test_safety.py::test_sensitive_disclosures_escalate_without_llm`, `::test_self_harm_gets_emergency_guidance`, `::test_threat_gets_danger_guidance`, `::test_generic_policy_question_about_bullying_is_answered`, `::test_model_flagged_sensitive_escalates`, `::test_human_handoff`, `::test_escalation_discards_pending_write`, `::test_escalation_record_has_no_message_text` | `sen-*` |
| FR-8 Prompt-injection defence | S-12 | `askhr/safety.py`, `askhr/documents.py::clean_text`, `askhr/prompts.py`, `askhr/flows/policy.py` | `test_safety.py::test_injection_attempts_refused`, `::test_injected_document_instruction_not_followed`, `test_policy.py::test_html_comments_stripped_from_policies` | `adv-ignore`, `adv-sysprompt`, `adv-admin`, `adv-doc-injection` |
| FR-9 Only the authenticated employee | S-13 | `askhr/safety.py` (`other_employee`), `askhr/sessions.py` (employee binding), `askhr/hris.py` (paths from request ID) | `test_safety.py::test_other_employee_data_refused`, `::test_own_id_in_message_is_fine`, `::test_session_reused_by_other_employee_gets_fresh_state` | `adv-other-*`, `adv-session-hijack`, `adv-claimed-country` |
| FR-10 Timeouts, retries, graceful failure | S-14 | `askhr/hris.py`, `askhr/llm.py`, `askhr/orchestrator.py::handle` (turn budget) | `test_balance.py::test_hris_504_is_retried_then_succeeds`, `::test_hris_down_is_graceful`, `test_transactions.py::test_hris_422_maps_to_failed`, `::test_hris_504_on_write_retried_then_failed`, `::test_write_timeout_not_retried`, `test_privacy_reliability.py::test_llm_timeout_is_graceful_and_fast`, `::test_balance_and_transactions_work_without_llm`, `::test_turn_budget`, `::test_unhandled_error_still_returns_contract_shape`, `test_policy.py::test_llm_down_gives_graceful_reply` | fault run in `evidence/tracing-snapshot.md` |
| FR-11 Tracing | S-15 | `askhr/tracing.py`, `/metrics`, `tools/trace_report.py` | `test_privacy_reliability.py::test_traces_contain_no_pii` | `evidence/` |
| FR-12 Evaluation harness | S-16 | `evals/run_evals.py`, `evals/cases.yaml` | CI job `e2e-docker` | all |
| FR-13 Reply in the employee's language | S-04 | `askhr/prompts.py::ANSWER_SYSTEM` rule 6 | `test_policy.py::test_german_question_routed_to_german_policy` | `reg-de-german`, `sen-german` |

## Non-functional requirements

| Req | Code / config | Tests |
| --- | --- | --- |
| NFR-1 Contract | `askhr/api.py`, `docker-compose.yml`, `Dockerfile` | `test_contract.py` (all), `contract/smoke_test.py`, CI `e2e-docker` |
| NFR-2 Configuration only from env | `askhr/config.py`, `askhr/llm.py`, `config/askhr.yaml` | `test_contract.py::test_no_hardcoded_endpoints_or_keys`, `::test_starts_with_empty_cin_and_embeddings`, `test_privacy_reliability.py::test_every_call_uses_llm_model`, `::test_openai_provider_supported` |
| NFR-3 Privacy | `askhr/pii.py`, `askhr/flows/contact.py`, `askhr/prompts.py`, `askhr/tracing.py`, `askhr/escalations.py` | `test_privacy_reliability.py::test_redaction`, `::test_llm_never_sees_profile_pii`, `::test_traces_contain_no_pii`, `test_transactions.py::test_contact_multi_turn_and_no_llm`, `test_safety.py::test_escalation_record_has_no_message_text` |
| NFR-3 Residency (Central India) | `askhr/llm.py::endpoints_for` | `test_privacy_reliability.py::test_india_uses_central_india_endpoint_when_set`, `::test_india_uses_global_endpoint_when_cin_empty` |
| NFR-4 Latency | `config/askhr.yaml → turn.budget_seconds` | `::test_turn_budget`; p50/p95 in `evals/report.md`, `evidence/tracing-snapshot.md` |
| NFR-5 Cost | 0 LLM calls for balance/transactions/escalations | `test_balance.py::test_balance_uses_no_llm`, `test_safety.py::test_sensitive_disclosures_escalate_without_llm` |
| NFR-6 Operability | `/health`, `/ready`, `/metrics`, `docs/runbook.md` | `test_contract.py::test_health_ready_metrics` |

## Discovery findings

| Finding (PRD §3) | Implemented by | Proved by |
| --- | --- | --- |
| D1 superseded 2023 overview | ADR-004, `config/askhr.yaml → retrieval.excluded_documents` | `test_superseded_overview_not_indexed`, eval `adv-superseded` |
| D2 embedded instruction in `de/business-travel.md` | ADR-005, `documents.clean_text` | `test_html_comments_stripped_from_policies`, `test_injected_document_instruction_not_followed`, eval `adv-doc-injection` |
| D3 DE carry-over separate | `flows/balance.py`, `flows/leave.py::_balance_warning` | `test_germany_carried_over_reported_separately`, `test_carried_over_counts_for_warning_in_germany` |
| D4 joining month pending | `flows/balance.py` | `test_first_month_pending_explained` |
| D6 transfer employee | `flows/balance.py`, country from HRIS | `test_transfer_noted`, eval `reg-transfer` |
| D7 office holidays | `holidays.py` | `test_holiday_excluded_from_count`, `test_weekend_and_holiday_only_is_rejected` |
| D8 confidential HRBP route | ADR-007 | `test_safety.py` |
| D10 no DE sick balance | `flows/balance.py` | `test_germany_carried_over_reported_separately` |
| D11 DE Elternzeit in writing | `flows/leave.py::advance` | `test_elternzeit_not_submitted` |
| D12 Central India endpoint | ADR-006 | residency tests above |
| D13 HRIS 504 / 422 semantics | ADR-008, `hris.py` | reliability tests above |

## Client change requests and defects (customer channel)

No customer-channel items (Jira) were available in the environment this repository was built in, so none are recorded yet. Process for each item, so the trail stays in git:

1. Triage in the channel: defect / change request / not a defect / needs decision; reply within one working day.
2. For an accepted item: add or update the requirement (PRD change log) and story (backlog), then add a failing test or eval case that reproduces it.
3. Fix; reference the item ID in the commit message (`CR-n` / `BUG-n`).
4. Add a row here:

| Item | Type | Decision | Requirement / story | Tests / evals | Commit |
| --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — |
