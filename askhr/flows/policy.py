"""Policy Q&A (S-04..S-07): country-filtered retrieval, JSON answer, citation check."""
from __future__ import annotations

from .. import messages, prompts
from ..llm import LLMError, parse_json_object
from .common import Ctx, TurnResult


async def run(ctx: Ctx) -> TurnResult:
    k = int(ctx.c.settings.cfg("retrieval", "top_k", default=6))
    sections = ctx.c.retriever.search(ctx.redacted, ctx.country, k=k)
    if not sections:
        return TurnResult(messages.NOT_COVERED, intent="policy_question")
    if not ctx.c.llm.configured:
        return TurnResult(messages.LLM_UNAVAILABLE, intent="policy_question")
    system, msgs = prompts.answer_messages(ctx.redacted, sections, ctx.country, ctx.office, ctx.today.isoformat())
    max_tokens = int(ctx.c.settings.cfg("llm", "answer_max_tokens", default=700))
    try:
        res = await ctx.c.llm.complete(system=system, messages=msgs, max_tokens=max_tokens, purpose="answer",
                                       country=ctx.country)
    except LLMError:
        return TurnResult(messages.LLM_UNAVAILABLE, intent="policy_question")
    data = parse_json_object(res.text)
    if not data:
        return TurnResult(messages.NOT_COVERED, intent="policy_question")
    answer = str(data.get("answer") or "").strip()
    ids = data.get("citations") or []
    if not isinstance(ids, list):
        ids = [ids]
    cited = []
    for cid in ids:
        if isinstance(cid, str) and cid.strip().upper().startswith("S"):
            try:
                idx = int(cid.strip()[1:]) - 1
            except ValueError:
                continue
            if 0 <= idx < len(sections) and sections[idx] not in cited:
                cited.append(sections[idx])
    if data.get("answerable") is not True or not answer or not cited:
        return TurnResult(messages.NOT_COVERED, intent="policy_question")
    sources = "; ".join(s.citation for s in cited[:3])
    return TurnResult(f"{answer}\n\nSource: {sources}", intent="policy_question")
