# ADR-002: Lexical (BM25) retrieval over sectioned policies, no embeddings in v1

**Status:** Accepted · **Date:** 2026-12-03

## Context
The corpus is 11 active documents (~25 k words); employees ask in English and sometimes German; the policies are bilingual in places (German headings). Hosted embeddings are optional in the contract.

## Decision
Split documents into numbered sections at startup and index them with BM25 (`rank-bm25`), filtered by `country ∈ {employee country, global}` *before* ranking. Top 6 sections go to the model. Section metadata (document title, section number, heading) is the citation.

## Consequences
- No extra network dependency or cost; deterministic and testable; country isolation is structural, not a ranking effect.
- Weaker on paraphrases. Mitigated by small query expansion (holiday/date terms, leave synonyms such as PTO/Urlaub/earned leave) and by sending 6 sections.
- Embeddings (`EMBEDDING_*`) can be added later as a re-ranker behind the same interface (`retrieval.Retriever.search`).
