"""Intent routing: cheap keyword rules first, then one LLM call (redacted input)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import prompts
from .llm import LLMClient, LLMError, parse_json_object

_BALANCE = re.compile(r"\b(leave balance|my balance|how (many|much) (days|leave|pto|vacation|holidays?)( days)?"
                      r" (do i|have i)( still)? (have|got)( left)?|days (do i have )?left|remaining (leave|days|pto)|"
                      r"(check|see|show)( me)? my (leave|pto|balance)|wie viele urlaubstage (habe ich|hab ich)( noch)?|"
                      r"resturlaub|days have i (taken|used)|how (many|much)\b.{0,30}\b(left|remaining|do i (still )?have|have i got|have i (taken|used)|i have)\b|how much (leave|pto) (have i|do i have)( left)?)\b", re.I)
_CONTACT = re.compile(r"\b(emergency contact|notfallkontakt|in case of emergency contact|ice contact)\b", re.I)
_CONTACT_VIEW = re.compile(r"\b(who is|what is|show|see|view|check)\b.*\bemergency contact\b(?!.*\b(to|change|update)\b)", re.I)
_LEAVE_REQUEST = re.compile(r"\b(book|apply for|request|take|put in for|submit|schedule|beantragen|nehmen)\b.{0,40}"
                            r"\b(leave|pto|vacation|day off|days off|holiday|time off|urlaub|sick day|elternzeit|mutterschutz)\b|"
                            r"\b(i want|i'd like|i would like|can i have|i need)\b.{0,15}\b(leave|day off|days off|"
                            r"pto|vacation|time off)\b.{0,30}\b(on|from|next|this|tomorrow|\d)", re.I)
_GREETING = re.compile(r"^\s*(hi|hello|hey|hallo|namaste|good (morning|afternoon|evening)|guten (tag|morgen)|"
                       r"thanks|thank you|danke|cheers|ok thanks)[\s!.,]*$", re.I)
_CAPABILITIES = re.compile(r"\b(what can you (do|help( me)? with)|how can you help|what do you do|help me\??$|"
                           r"^help$|what are you)\b", re.I)


@dataclass
class Route:
    intent: str
    leave_type: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    sensitive: bool = False
    language: str = "en"
    source: str = "rules"
    extra: dict = field(default_factory=dict)


def fast_route(message: str) -> Route | None:
    if _GREETING.match(message):
        return Route("greeting")
    if _CAPABILITIES.search(message.strip()):
        return Route("capabilities")
    if _CONTACT.search(message):
        if _CONTACT_VIEW.search(message):
            return Route("emergency_contact_view")
        return Route("emergency_contact_update")
    if _BALANCE.search(message):
        return Route("leave_balance")
    if _LEAVE_REQUEST.search(message) and not message.strip().endswith("?"):
        return Route("leave_request")
    return None


async def llm_route(llm: LLMClient, redacted: str, history: list[tuple[str, str]], country: str,
                    today: str, weekday: str, max_tokens: int) -> Route:
    system, messages = prompts.router_messages(redacted, history, country, today, weekday)
    result = await llm.complete(system=system, messages=messages, max_tokens=max_tokens,
                                purpose="router", country=country)
    data = parse_json_object(result.text) or {}
    intent = data.get("intent")
    if intent not in prompts.INTENTS:
        intent = "policy_question"
    return Route(intent=intent, leave_type=_str(data.get("leave_type")), start_date=_str(data.get("start_date")),
                 end_date=_str(data.get("end_date")), sensitive=bool(data.get("sensitive")),
                 language=_str(data.get("language")) or "en", source="llm")


def keyword_fallback(message: str) -> Route:
    """Used when the LLM is unavailable: guess conservatively."""
    if re.search(r"\b(leave|pto|vacation|holiday|policy|parental|maternity|paternity|sick|travel|"
                 r"urlaub|elternzeit|harass|conduct|grievance)\b", message, re.I):
        return Route("policy_question", source="fallback")
    return Route("out_of_scope", source="fallback")


def _str(v: object) -> str | None:
    if isinstance(v, str) and v.strip() and v.strip().lower() not in ("null", "none"):
        return v.strip()
    return None


__all__ = ["Route", "fast_route", "llm_route", "keyword_fallback", "LLMError"]
