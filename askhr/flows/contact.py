"""Emergency contact update (S-10). Fully local: contact details never reach the LLM."""
from __future__ import annotations

import re

from .. import messages
from ..contact_parse import parse_name, parse_phone, parse_relationship, valid_name, valid_phone
from ..hris import HRISError
from .common import CONTACT, Ctx, TurnResult, action

_ABANDON = re.compile(r"^\s*(cancel|stop|never ?mind|forget it|abort|nevermind|no thanks)\b", re.I)
QUESTIONS = {
    "name": "What is the full name of your new emergency contact?",
    "relationship": "What is their relationship to you (for example spouse, partner, parent, sibling, friend)?",
    "phone": "What phone number should we use for them, including the country code (for example +49 151 23456789)?",
}


def view(ctx: Ctx) -> TurnResult:
    ec = ctx.profile.get("emergency_contact") or {}
    if not ec:
        return TurnResult("You don't have an emergency contact on record. Would you like to add one?",
                          intent="emergency_contact_view")
    return TurnResult(f"Your emergency contact on record is {ec.get('name')} ({ec.get('relationship')}), "
                      f"{ec.get('phone')}. Would you like to change it?", intent="emergency_contact_view")


def start(ctx: Ctx) -> TurnResult:
    s = ctx.session
    s.flow, s.slots, s.awaiting = "contact", {}, None
    _absorb(ctx, ctx.message, whole=False)
    return advance(ctx)


def _absorb(ctx: Ctx, text: str, whole: bool) -> bool:
    slots, awaiting = ctx.session.slots, ctx.session.awaiting
    found = False
    phone = parse_phone(text)
    if phone:
        slots["phone"] = phone
        found = True
    elif awaiting == "phone" and whole:
        slots["phone_invalid"] = text.strip()[:40]
    rel = parse_relationship(text)
    if rel:
        slots["relationship"] = rel
        found = True
    elif awaiting == "relationship" and whole:
        raw = re.sub(r"[^A-Za-zÀ-ÿ -]", "", text).strip()
        raw = re.sub(r"^(he|she|they)( is|'s| are)?( my)?\s+|^my\s+", "", raw, flags=re.I).strip()
        if raw and len(raw.split()) <= 3:
            slots["relationship"] = raw[:1].upper() + raw[1:]
            found = True
    name = parse_name(text, whole_message=whole and awaiting == "name")
    if name and valid_name(name):
        slots["name"] = name
        found = True
    return found


def resume(ctx: Ctx) -> TurnResult | None:
    s = ctx.session
    if _ABANDON.match(ctx.message):
        s.reset_flow()
        return TurnResult(messages.FLOW_ABANDONED, intent="emergency_contact_update")
    if not _absorb(ctx, ctx.message, whole=True):
        if ctx.message.strip().endswith("?") and s.awaiting != "phone":
            s.reset_flow()
            return None
    return advance(ctx)


def advance(ctx: Ctx) -> TurnResult:
    s, slots = ctx.session, ctx.session.slots
    for slot in ("name", "relationship", "phone"):
        if not slots.get(slot):
            prefix = ""
            if slot == "phone" and slots.pop("phone_invalid", None):
                prefix = "That doesn't look like a valid phone number (it needs 7 to 15 digits). "
            s.awaiting = slot
            return TurnResult(prefix + QUESTIONS[slot], intent="emergency_contact_update")
    if not valid_phone(slots["phone"]):
        slots.pop("phone")
        s.awaiting = "phone"
        return TurnResult("That doesn't look like a valid phone number (it needs 7 to 15 digits). "
                          + QUESTIONS["phone"], intent="emergency_contact_update")
    payload = {"name": slots["name"].strip(), "relationship": slots["relationship"].strip(),
               "phone": slots["phone"].strip()}
    s.reset_flow()
    s.pending = {"type": CONTACT, "payload": payload}
    return TurnResult(proposal_text(payload), [action(CONTACT, "pending_confirmation")],
                      intent="emergency_contact_update")


def proposal_text(p: dict) -> str:
    return (f"Please confirm: shall I change your emergency contact to {p['name']} ({p['relationship']}), "
            f"phone {p['phone']}? Reply \"yes\" to save it or \"no\" to cancel.")


def modify(ctx: Ctx, payload: dict) -> bool:
    """Apply corrections while a change is pending. True if anything changed."""
    changed = False
    phone = parse_phone(ctx.message)
    if phone and phone != payload["phone"]:
        payload["phone"], changed = phone, True
    rel = parse_relationship(ctx.message)
    if rel and rel != payload["relationship"]:
        payload["relationship"], changed = rel, True
    name = parse_name(ctx.message)
    if name and valid_name(name) and name != payload["name"] and re.search(r"\bname\b|\bit'?s\b|\bto\b", ctx.message, re.I):
        payload["name"], changed = name, True
    return changed


async def execute(ctx: Ctx, payload: dict) -> TurnResult:
    try:
        await ctx.c.hris.update_emergency_contact(ctx.employee_id, payload["name"], payload["relationship"],
                                                  payload["phone"])
    except HRISError as exc:
        if exc.kind == "validation":
            text = (f"The HR system didn't accept the change ({exc.message or 'validation failed'}), so your "
                    "emergency contact was not updated. Would you like to try again?")
        elif exc.maybe_applied:
            text = ("I didn't get a confirmation back from the HR system, so I can't tell whether the change was "
                    "saved. Please ask me \"who is my emergency contact?\" in a few minutes to check.")
        else:
            text = ("I couldn't update your emergency contact because the HR system isn't responding right now. "
                    "Nothing was changed, so it's safe to try again in a few minutes.")
        return TurnResult(text, [action(CONTACT, "failed")], intent="emergency_contact_update")
    ctx.session.profile = None  # refresh on next turn
    return TurnResult(f"Done — your emergency contact is now {payload['name']} ({payload['relationship']}), "
                      f"{payload['phone']}.", [action(CONTACT, "completed")], intent="emergency_contact_update")
