"""Leave balance lookup (S-08). Template reply, no LLM."""
from __future__ import annotations

import datetime as dt

from .. import messages
from ..hris import HRISError
from .common import Ctx, TurnResult, fmt_days

ANNUAL_LABEL = {"US": "PTO (annual leave)", "IN": "Earned (annual) leave", "DE": "Annual leave (Urlaub)"}
SICK_LABEL = {"US": "Sick leave", "IN": "Sick and casual leave", "DE": "Sick leave"}
JOINING_SECTION = {"US": "us/annual-pto.md#3.2", "IN": "in/annual-leave.md#3.2", "DE": "de/urlaub.md#3.2"}
DE_SICK_SECTION = "de/urlaub.md#6.1"
COUNTRY = {"US": "the US", "IN": "India", "DE": "Germany"}


async def run(ctx: Ctx) -> TurnResult:
    try:
        lb = await ctx.c.hris.get_leave_balance(ctx.employee_id)
    except HRISError as exc:
        if exc.kind == "not_found":
            return TurnResult(messages.PROFILE_NOT_FOUND, intent="leave_balance")
        return TurnResult(messages.HRIS_UNAVAILABLE.format(what="check your leave balance"), intent="leave_balance")
    return TurnResult(format_balance(ctx, lb), intent="leave_balance")


def format_balance(ctx: Ctx, lb: dict) -> str:
    country = ctx.country
    lines = ["Here's your current leave balance:"]
    balances = lb.get("balances") or []
    seen_sick = False
    for b in balances:
        t = str(b.get("type", "")).lower()
        avail = float(b.get("days_available", 0) or 0)
        taken = float(b.get("days_taken", 0) or 0)
        if t == "annual":
            label = ANNUAL_LABEL.get(country, "Annual leave")
        elif t == "sick":
            label = SICK_LABEL.get(country, "Sick leave")
            seen_sick = True
        else:
            label = f"{t.capitalize()} leave"
        lines.append(f"• {label}: {fmt_days(avail)} available ({fmt_days(taken)} taken).")
    carried = lb.get("carried_over") or {}
    if carried and float(carried.get("days", 0) or 0) > 0:
        lines.append(f"• Carried over from {carried.get('from_year')}: {fmt_days(float(carried['days']))}. "
                     "These are in addition to your available annual leave above, which does not include them.")
    notes = []
    if lb.get("first_month_pending"):
        sec = ctx.c.retriever.by_id.get(JOINING_SECTION.get(country, ""))
        cite = f" ({sec.citation})" if sec else ""
        notes.append("Your joining-month leave hasn't been credited yet: it is posted at the month-end payroll run, "
                     "so your annual balance will update after that. Leave for the joining month is calculated "
                     f"under your country's joining-month rule{cite}.")
    transfer = ctx.profile.get("transfer") or {}
    if transfer.get("from_country") and transfer.get("date"):
        try:
            when = dt.date.fromisoformat(transfer["date"]).strftime("%d %B %Y").lstrip("0")
        except ValueError:
            when = transfer["date"]
        notes.append(f"Your record shows a transfer from {COUNTRY.get(transfer['from_country'], transfer['from_country'])} "
                     f"to {COUNTRY.get(country, country)} on {when}; accruals from that date follow the policy for "
                     f"{COUNTRY.get(country, country)}.")
    if country == "DE" and not seen_sick:
        sec = ctx.c.retriever.by_id.get(DE_SICK_SECTION)
        cite = f" ({sec.citation})" if sec else ""
        notes.append("Sick leave in Germany isn't tracked as a balance: tell your manager on the first day of illness, "
                     f"and a medical certificate is needed from day 4 of the absence{cite}.")
    if notes:
        lines.append("")
        lines.extend(notes)
    lines.append("\nWould you like to apply for leave?")
    return "\n".join(lines)
