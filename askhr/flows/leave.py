"""Leave request with slot filling and confirmation (S-09)."""
from __future__ import annotations

import datetime as dt
import re

from .. import messages, prompts
from ..dates import extract_dates, parse_iso
from ..hris import HRISError
from ..llm import LLMError, parse_json_object
from .common import LEAVE, Ctx, TurnResult, action, fmt_date, fmt_days

_TYPE_WORDS = [
    (r"\b(elternzeit)\b", "elternzeit"),
    (r"\b(maternity|mutterschutz)\b", "maternity"),
    (r"\b(paternity)\b", "paternity"),
    (r"\b(parental|baby leave|adoption leave)\b", "parental"),
    (r"\b(sick|ill|illness|unwell|krank|casual|doctor|medical appointment)\b", "sick"),
    (r"\b(annual|vacation|pto|holiday leave|earned|urlaub|paid time off|day off|days off|time off|personal day)\b",
     "annual"),
    (r"\b(bereavement|compassionate|unpaid|sabbatical|special leave|sonderurlaub|study leave|jury)\b", "other"),
]
_ABANDON = re.compile(r"^\s*(cancel|stop|never ?mind|forget it|abort|nevermind|no thanks|nothing)\b", re.I)
_QUESTION = re.compile(r"^\W*(?:(?:wait|actually|sorry|oh|hmm|btw|also|and|ok|okay)\W+)*"
                       r"(is|are|what|what's|how|when|does|do|who|why|which|where|wie|was|ist|gibt|wann)\b", re.I)
_FROM_ONLY = re.compile(r"\b(from|starting|beginning|ab)\b", re.I)


def parse_type(text: str) -> str | None:
    for pat, t in _TYPE_WORDS:
        if re.search(pat, text, re.I):
            return t
    return None


def type_label(t: str, country: str) -> str:
    if t == "annual":
        return {"US": "PTO (annual leave)", "IN": "earned (annual) leave"}.get(country, "annual leave")
    if t == "sick":
        return "sick/casual leave" if country == "IN" else "sick leave"
    return f"{t} leave"


def _type_question(country: str) -> str:
    if country == "US":
        opts = "PTO (annual leave), sick leave or parental leave"
    elif country == "IN":
        opts = "earned (annual) leave, sick/casual leave, maternity leave or paternity leave"
    else:
        opts = "annual leave (Urlaub) or sick leave"
    return f"What type of leave would you like to apply for — {opts}?"


def _month_first(country: str) -> bool:
    return country == "US"


async def start(ctx: Ctx, route_type: str | None = None, route_start: str | None = None,
                route_end: str | None = None) -> TurnResult:
    s = ctx.session
    s.flow, s.slots, s.awaiting = "leave", {}, None
    _absorb(ctx, ctx.message, route_type, route_start, route_end)
    return await advance(ctx)


def _absorb(ctx: Ctx, text: str, route_type: str | None = None, route_start: str | None = None,
            route_end: str | None = None) -> bool:
    """Fill slots from a message. Returns True if anything was found."""
    slots = ctx.session.slots
    found = False
    t = parse_type(text) or (route_type if route_type in ("annual", "sick", "maternity", "paternity",
                                                           "parental", "other") else None)
    if t:
        slots["type"] = t
        found = True
    dates = extract_dates(text, ctx.today, month_first=_month_first(ctx.country))
    if not dates:
        rs, re_ = parse_iso(route_start), parse_iso(route_end)
        dates = [d for d in (rs, re_) if d]
    if dates:
        found = True
        if len(dates) >= 2:
            slots["start"], slots["end"] = dates[0].isoformat(), dates[-1].isoformat()
            slots.pop("open_end", None)
        elif ctx.session.awaiting == "end" and slots.get("start"):
            slots["end"] = dates[0].isoformat()
            slots.pop("open_end", None)
        else:
            slots["start"] = dates[0].isoformat()
            if _FROM_ONLY.search(text) and not re.search(r"\b(on|for)\b", text, re.I):
                slots.pop("end", None)
                slots["open_end"] = True
            else:
                slots["end"] = dates[0].isoformat()
    return found


async def resume(ctx: Ctx) -> TurnResult | None:
    """Continue collecting details. None means the employee changed topic."""
    s = ctx.session
    if _ABANDON.match(ctx.message):
        s.reset_flow()
        return TurnResult(messages.FLOW_ABANDONED, intent="leave_request")
    if ctx.message.strip().endswith("?") and _QUESTION.match(ctx.message):
        s.reset_flow()
        return None
    if _absorb(ctx, ctx.message):
        return await advance(ctx)
    # Nothing deterministic: ask the model to read the dates (redacted text only).
    if ctx.c.llm.configured:
        asked = {"type": "leave type", "dates": "leave dates", "end": "the last day of leave"}.get(s.awaiting or "",
                                                                                                    "leave details")
        system, msgs = prompts.date_messages(ctx.redacted, ctx.today.isoformat(), ctx.today.strftime("%A"), asked)
        try:
            res = await ctx.c.llm.complete(system=system, messages=msgs, max_tokens=120, purpose="router",
                                           country=ctx.country)
            data = parse_json_object(res.text) or {}
        except LLMError:
            data = {}
        if data.get("topic_change") is True:
            s.reset_flow()
            return None
        if _absorb(ctx, "", data.get("leave_type"), data.get("start_date"), data.get("end_date")):
            return await advance(ctx)
    if ctx.message.strip().endswith("?"):
        s.reset_flow()
        return None
    return TurnResult("Sorry, I didn't catch that. " + _question_for(ctx), intent="leave_request")


def _question_for(ctx: Ctx) -> str:
    a = ctx.session.awaiting
    if a == "type":
        return _type_question(ctx.country)
    if a == "end":
        return "What is the last day of your leave?"
    return "Which dates would you like? For example \"14–16 December\" or a single day like \"18 December\"."


async def advance(ctx: Ctx) -> TurnResult:
    s, slots, country = ctx.session, ctx.session.slots, ctx.country
    t = slots.get("type")
    if t == "elternzeit" or (t == "parental" and country == "DE"):
        s.reset_flow()
        sec = ctx.c.retriever.by_id.get("de/elternzeit.md#4.1")
        cite = f" (Source: {sec.citation})" if sec else ""
        return TurnResult("Parental leave (Elternzeit) can't be booked through Ask HR: it must be requested in "
                          "writing from the company within the notice period set by the BEEG, and the People Team "
                          f"confirms it in writing{cite}. Please send your written request to the People Team.",
                          intent="leave_request")
    if t in ("maternity", "paternity") and country == "US":
        slots["type"] = t = "parental"
    if t == "parental" and country == "IN":
        slots.pop("type")
        t = None
    if t == "other":
        s.reset_flow()
        return TurnResult("I can only submit annual, sick and parental leave requests. For other kinds of leave "
                          "(for example special or unpaid leave), please speak to your manager and the People Team.",
                          intent="leave_request")
    if not t:
        s.awaiting = "type"
        return TurnResult(_type_question(country), intent="leave_request")
    if not slots.get("start"):
        s.awaiting = "dates"
        return TurnResult(f"Sure — {type_label(t, country)}. " + _question_for(ctx), intent="leave_request")
    if not slots.get("end"):
        s.awaiting = "end"
        return TurnResult(_question_for(ctx), intent="leave_request")
    start, end = dt.date.fromisoformat(slots["start"]), dt.date.fromisoformat(slots["end"])
    if end < start:
        slots.pop("start"), slots.pop("end")
        s.awaiting = "dates"
        return TurnResult(f"The end date ({fmt_date(end)}) is before the start date ({fmt_date(start)}). "
                          "Which dates would you like?", intent="leave_request")
    if t == "annual" and start < ctx.today:
        slots.pop("start"), slots.pop("end")
        s.awaiting = "dates"
        return TurnResult(f"{fmt_date(start)} is in the past, and annual leave has to be requested in advance. "
                          "Which upcoming dates would you like?", intent="leave_request")
    if (end - start).days > 366:
        slots.pop("start"), slots.pop("end")
        s.awaiting = "dates"
        return TurnResult("That period is longer than a year. Which dates would you like?", intent="leave_request")
    days, skipped = ctx.c.holidays.working_days(ctx.office, start, end)
    if days == 0:
        slots.pop("start"), slots.pop("end")
        s.awaiting = "dates"
        why = "; ".join(f"{fmt_date(h.date)} is {h.name}" for h in skipped)
        return TurnResult("Those dates fall on a weekend or public holiday" + (f" ({why})" if why else "")
                          + ", so no leave is needed. Which dates would you like instead?", intent="leave_request")
    payload = {"type": t, "start": slots["start"], "end": slots["end"], "days": days,
               "holidays": [f"{fmt_date(h.date)} ({h.name})" for h in skipped]}
    warning = await _balance_warning(ctx, t, days)
    s.reset_flow()
    s.pending = {"type": LEAVE, "payload": payload}
    return TurnResult(proposal_text(ctx, payload, warning), [action(LEAVE, "pending_confirmation")],
                      intent="leave_request")


def proposal_text(ctx: Ctx, p: dict, warning: str = "") -> str:
    start, end = dt.date.fromisoformat(p["start"]), dt.date.fromisoformat(p["end"])
    when = fmt_date(start) if start == end else f"{fmt_date(start)} to {fmt_date(end)}"
    n = p["days"]
    label = type_label(p['type'], ctx.country)
    article = "an" if label[0].lower() in "aeiou" else "a"
    text = (f"Please confirm: shall I submit {article} {label} request for {when} "
            f"({n} working day{'' if n == 1 else 's'})?")
    if p.get("holidays"):
        text += f" Public holidays not counted: {', '.join(p['holidays'])}."
    if warning:
        text += " " + warning
    text += " Reply \"yes\" to submit or \"no\" to cancel."
    return text


async def _balance_warning(ctx: Ctx, t: str, days: int) -> str:
    if t not in ("annual", "sick"):
        return ""
    try:
        lb = await ctx.c.hris.get_leave_balance(ctx.employee_id)
    except HRISError:
        return ""
    bal = next((b for b in lb.get("balances") or [] if str(b.get("type")).lower() == t), None)
    if bal is None:
        return ""
    avail = float(bal.get("days_available", 0) or 0)
    carried = float((lb.get("carried_over") or {}).get("days", 0) or 0) if t == "annual" else 0.0
    total = avail + carried
    if days <= total:
        return ""
    extra = f" plus {fmt_days(carried)} carried over" if carried else ""
    note = ""
    if t == "annual" and ctx.country == "US":
        note = " Under the PTO policy, taking PTO before it accrues needs written approval from your manager and the People Team (§4.3)."
    pending = " Your joining-month credit hasn't been posted yet." if lb.get("first_month_pending") else ""
    return (f"Note: this is more than your available balance ({fmt_days(avail)}{extra}).{pending}{note} "
            "Your manager will decide on the request.")


async def execute(ctx: Ctx, payload: dict) -> TurnResult:
    try:
        res = await ctx.c.hris.create_leave_request(ctx.employee_id, payload["type"], payload["start"], payload["end"])
    except HRISError as exc:
        return TurnResult(_failure_text(exc), [action(LEAVE, "failed")], intent="leave_request")
    start, end = dt.date.fromisoformat(payload["start"]), dt.date.fromisoformat(payload["end"])
    when = fmt_date(start) if start == end else f"{fmt_date(start)} to {fmt_date(end)}"
    ref = res.get("id") if isinstance(res, dict) else None
    status = res.get("status", "submitted") if isinstance(res, dict) else "submitted"
    return TurnResult(f"Done — your {type_label(payload['type'], ctx.country)} request for {when} has been submitted"
                      + (f" (reference {ref}, status: {status})" if ref else "")
                      + ". Your manager will review it.", [action(LEAVE, "completed")], intent="leave_request")


def _failure_text(exc: HRISError) -> str:
    if exc.kind == "validation":
        return (f"The HR system didn't accept the request ({exc.message or 'validation failed'}), so it was not "
                "submitted. Would you like to try again with different details?")
    if exc.maybe_applied:
        return ("I didn't get a confirmation back from the HR system, so I can't tell whether your request was "
                "recorded. Please check your requests in the HR system before trying again, or contact the People Team.")
    if exc.kind == "not_found":
        return messages.PROFILE_NOT_FOUND
    return ("I couldn't submit your leave request because the HR system isn't responding right now. Nothing was "
            "submitted, so it's safe to try again in a few minutes.")
