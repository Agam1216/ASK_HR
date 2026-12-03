# ADR-004: Exclude the 2023 Leave Policy Overview from retrieval

**Status:** Accepted (pending client confirmation Q1) · **Date:** 2026-12-03

## Context
`global/leave-overview-2023.pdf` §2 states a global standard of 20 days of annual leave. The 2026 local policies state 15 (US), 18 (IN) and 30 (DE). If both are retrieved, the model may quote 20 days — a wrong answer about leave, which the brief names as the trust risk.

## Decision
List the document in `config/askhr.yaml → retrieval.excluded_documents`. It is not indexed. The list is configuration so the client's team can change it without code.

## Consequences
Questions are answered from the current local policies only. If the client says the overview is still valid for some point, remove it from the list and add a test.
