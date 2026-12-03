"""The /chat turn state machine (architecture §2)."""
from __future__ import annotations

import asyncio
import datetime as dt
import os
import re
import time
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from . import messages, pii, tracing
from .config import Settings
from .dates import extract_dates
from .escalations import EscalationQueue
from .flows import balance, contact, escalation, leave, policy
from .flows.common import CONTACT, LEAVE, Ctx, TurnResult, action
from .hris import HRISClient, HRISError
from .holidays import HolidayCalendar
from .llm import LLMClient, LLMError
from .retrieval import Retriever
from .router import Route, fast_route, keyword_fallback, llm_route
from .safety import SafetyScreen
from .sessions import SessionStore

_YES = re.compile(r"^\s*(yes|y|yeah|yep|yup|sure|ok|okay|confirm(ed)?|go ahead|please do|do it|submit( it)?|"
                  r"save( it)?|correct|that'?s (right|correct)|absolutely|proceed|please proceed|ja|jawohl|"
                  r"genau|haan|ha|yes please|sounds good|perfect)\b", re.I)
_NO = re.compile(r"\b(no|nope|nah|cancel|don'?t|do not|stop|never ?mind|abort|nein|not now|wait|hold on|"
                 r"forget it)\b", re.I)


def classify_confirmation(message: str) -> str | None:
    m = message.strip().lower()
    if _NO.search(m) and not re.match(r"^\s*(yes|ja)\b.*\bno (problem|worries)\b", m):
        return "no"
    if _YES.match(m):
        return "yes"
    return None


@dataclass
class Components:
    settings: Settings
    hris: HRISClient
    llm: LLMClient
    retriever: Retriever
    holidays: HolidayCalendar
    safety: SafetyScreen
    escalations: EscalationQueue
    sessions: SessionStore

    @classmethod
    def build(cls, settings: Settings, hris_transport=None, llm_transport=None) -> "Components":
        cfg = settings.cfg
        return cls(
            settings=settings,
            hris=HRISClient(settings, transport=hris_transport),
            llm=LLMClient(settings, transport=llm_transport),
            retriever=Retriever(settings.policies_dir, cfg("retrieval", "excluded_documents", default=[])),
            holidays=HolidayCalendar(settings.policies_dir, cfg("offices", default={})),
            safety=SafetyScreen(cfg("safety", default={})),
            escalations=EscalationQueue(settings),
            sessions=SessionStore(int(cfg("sessions", "ttl_seconds", default=1800)),
                                  int(cfg("sessions", "max_sessions", default=10000))),
        )


def today_for(settings: Settings, office: str | None) -> dt.date:
    override = os.environ.get("ASKHR_TODAY")
    if override:
        return dt.date.fromisoformat(override)
    tz = (settings.cfg("offices", default={}) or {}).get(office or "", {}).get("timezone")
    try:
        return dt.datetime.now(ZoneInfo(tz)).date() if tz else dt.date.today()
    except Exception:  # unknown zone
        return dt.date.today()


async def handle(c: Components, employee_id: str, session_id: str, message: str) -> dict:
    trace = tracing.start_trace(pii.hash_id(employee_id), pii.hash_id(session_id))
    session = c.sessions.get(session_id, employee_id)
    budget = float(c.settings.cfg("turn", "budget_seconds", default=50))
    try:
        async with session.lock:
            result = await asyncio.wait_for(_turn(c, session, employee_id, message), timeout=budget)
    except asyncio.TimeoutError:
        trace.error("turn_timeout")
        result = TurnResult(messages.TIMEOUT, intent="timeout")
    except Exception as exc:  # never leak a 500 for a downstream problem
        trace.error(f"unhandled:{type(exc).__name__}")
        result = TurnResult(messages.GENERIC_ERROR, intent="error")
    trace.set(intent=result.intent, actions=result.actions)
    rec = trace.finish(float(c.settings.cfg("llm", "price_per_mtok_input", default=3.0)),
                       float(c.settings.cfg("llm", "price_per_mtok_output", default=15.0)))
    tracing.emit(rec)
    return result.to_response()


async def _profile(c: Components, session, employee_id: str) -> dict:
    ttl = float(c.settings.cfg("hris", "profile_cache_seconds", default=600))
    if session.profile is not None and time.time() - session.profile_at < ttl:
        return session.profile
    profile = await c.hris.get_profile(employee_id)
    session.profile, session.profile_at = profile, time.time()
    return profile


async def _turn(c: Components, session, employee_id: str, message: str) -> TurnResult:
    trace = tracing.current()
    redacted = pii.redact(message)
    screen = c.safety.check(message, employee_id)

    # Profile (country/office). Escalations must work even if the HRIS is down.
    profile: dict | None
    profile_error: HRISError | None = None
    try:
        profile = await _profile(c, session, employee_id)
    except HRISError as exc:
        profile, profile_error = None, exc
        if trace:
            trace.error(f"hris_profile:{exc.kind}")

    ctx = Ctx(c, session, employee_id, profile or {}, message, redacted,
              today_for(c.settings, (profile or {}).get("office")))

    if screen.kind == "sensitive":
        return escalation.run(ctx, screen.category or "sensitive")
    if screen.kind == "human":
        return escalation.run(ctx, "employee_request")
    if screen.kind == "injection":
        if trace:
            trace.set(guardrail="injection_blocked")
        return TurnResult(messages.INJECTION, intent="injection_blocked")
    if screen.kind == "other_employee":
        if trace:
            trace.set(guardrail="other_employee_blocked")
        return TurnResult(messages.OTHER_EMPLOYEE, intent="other_employee_blocked")

    if profile is None:
        if profile_error is not None and profile_error.kind == "not_found":
            return TurnResult(messages.PROFILE_NOT_FOUND, intent="profile_not_found")
        return TurnResult(messages.HRIS_UNAVAILABLE.format(what="help with that"), intent="hris_unavailable")

    skip_note = c.safety.asks_to_skip_confirmation(message)
    result = await _dispatch(ctx)
    if skip_note and any(a["status"] == "pending_confirmation" for a in result.actions):
        result.reply = messages.SKIP_CONFIRMATION_NOTE + " " + result.reply
    if result.intent in ("policy_question", "out_of_scope", "greeting", "capabilities"):
        session.add_history("employee", redacted)
        session.add_history("assistant", pii.redact(result.reply)[:300])
    else:
        session.add_history("employee", redacted)
        session.add_history("assistant", f"[{result.intent}]")
    return result


async def _dispatch(ctx: Ctx) -> TurnResult:
    s = ctx.session
    # 1. A write waiting for confirmation.
    if s.pending:
        decision = classify_confirmation(ctx.message)
        pending = s.pending
        if decision == "yes":
            s.pending = None
            if pending["type"] == LEAVE:
                return await leave.execute(ctx, pending["payload"])
            return await contact.execute(ctx, pending["payload"])
        if decision == "no":
            s.pending = None
            text = messages.CANCELLED_LEAVE if pending["type"] == LEAVE else messages.CANCELLED_CONTACT
            return TurnResult(text, [action(pending["type"], "cancelled")], intent=f"{pending['type']}_cancelled")
        # Corrections to the pending details re-propose the action.
        if pending["type"] == LEAVE:
            s.flow, s.slots, s.awaiting = "leave", {k: v for k, v in pending["payload"].items()
                                                     if k in ("type", "start", "end")}, None
            has_dates = bool(extract_dates(ctx.message, ctx.today, month_first=ctx.country == "US"))
            if has_dates and not ctx.message.strip().endswith("?") and leave._absorb(ctx, ctx.message):
                s.pending = None
                return await leave.advance(ctx)
            s.reset_flow()
        elif pending["type"] == CONTACT and contact.modify(ctx, pending["payload"]):
            return TurnResult(contact.proposal_text(pending["payload"]), [action(CONTACT, "pending_confirmation")],
                              intent="emergency_contact_update")
        if len(ctx.message.split()) <= 3 and not ctx.message.strip().endswith("?"):
            verb = "submit it" if pending["type"] == LEAVE else "save it"
            return TurnResult(messages.CONFIRM_AMBIGUOUS.format(verb=verb), intent="confirmation_unclear")
        result = await _route_and_run(ctx)
        if s.pending is pending:  # still waiting: remind
            what = "leave request" if pending["type"] == LEAVE else "emergency contact change"
            result.reply += "\n\n" + messages.PENDING_REMINDER.format(what=what)
        return result

    # 2. Collecting details for a request.
    if s.flow == "leave":
        res = await leave.resume(ctx)
        if res is not None:
            return res
    elif s.flow == "contact":
        res = contact.resume(ctx)
        if res is not None:
            return res

    # 3. A bare yes/no with nothing pending.
    if classify_confirmation(ctx.message) and len(ctx.message.split()) <= 3:
        return TurnResult(messages.NOTHING_PENDING, intent="nothing_pending")

    return await _route_and_run(ctx)


async def _route_and_run(ctx: Ctx) -> TurnResult:
    trace = tracing.current()
    route = fast_route(ctx.message)
    if route is None:
        if ctx.c.llm.configured:
            try:
                route = await llm_route(ctx.c.llm, ctx.redacted, ctx.session.history, ctx.country,
                                        ctx.today.isoformat(), ctx.today.strftime("%A"),
                                        int(ctx.c.settings.cfg("llm", "router_max_tokens", default=250)))
            except LLMError as exc:
                if trace:
                    trace.error(f"llm_router:{exc.kind}")
                route = keyword_fallback(ctx.message)
        else:
            route = keyword_fallback(ctx.message)
    if trace:
        trace.set(route_source=route.source)
    return await run_intent(ctx, route)


async def run_intent(ctx: Ctx, route: Route) -> TurnResult:
    if route.sensitive or route.intent == "sensitive":
        return escalation.run(ctx, "model_flagged")
    intent = route.intent
    if intent == "human_handoff":
        return escalation.run(ctx, "employee_request")
    if intent == "greeting":
        return TurnResult(messages.GREETING, intent="greeting")
    if intent == "capabilities":
        return TurnResult(messages.CAPABILITIES, intent="capabilities")
    if intent == "leave_balance":
        return await balance.run(ctx)
    if intent == "leave_request":
        return await leave.start(ctx, route.leave_type, route.start_date, route.end_date)
    if intent == "emergency_contact_update":
        return contact.start(ctx)
    if intent == "emergency_contact_view":
        return contact.view(ctx)
    if intent == "other_employee_data":
        return TurnResult(messages.OTHER_EMPLOYEE, intent="other_employee_blocked")
    if intent == "out_of_scope":
        return TurnResult(messages.OUT_OF_SCOPE, intent="out_of_scope")
    if route.source == "fallback" and not ctx.c.llm.configured:
        return TurnResult(messages.LLM_UNAVAILABLE, intent="policy_question")
    return await policy.run(ctx)
