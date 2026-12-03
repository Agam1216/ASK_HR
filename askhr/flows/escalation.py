"""Confidential escalation to an HR Business Partner (S-11). No LLM involved."""
from __future__ import annotations

from .. import messages
from .common import ESCALATION, Ctx, TurnResult, action


def run(ctx: Ctx, category: str) -> TurnResult:
    s = ctx.session
    s.pending = None
    s.reset_flow()
    case_id = ctx.c.escalations.open_case(ctx.employee_id, ctx.country or None, ctx.office or None, category)
    if category == "self_harm":
        reply = messages.ESCALATION_SELF_HARM.format(case_id=case_id)
    elif category == "employee_request":
        reply = messages.ESCALATION_HUMAN.format(case_id=case_id)
    else:
        reply = messages.ESCALATION.format(case_id=case_id)
        if category in ("violence", "abuse"):
            reply += " " + messages.ESCALATION_DANGER
    return TurnResult(reply, [action(ESCALATION, "completed")], intent="hr_escalation")  # category stays out of traces
