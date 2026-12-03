"""Deterministic safety screens that run before any LLM call (ADR-005, ADR-007)."""
from __future__ import annotations

import re
from dataclasses import dataclass

_FIRST_PERSON = re.compile(r"\b(i|i'm|im|i've|i'd|i'll|me|my|mine|myself|we|we're|our|us|ich|mein|meine|mir|mich)\b",
                           re.IGNORECASE)
_EMP_ID = re.compile(r"\bE-\d{3,6}(?!\d)", re.IGNORECASE)
_OTHER_PERSON_DATA = re.compile(
    r"\b(my |a |the )?(colleague|coworker|co-worker|team ?mate|manager|boss|employee|direct report|"
    r"report|someone else|another employee|wife|husband|partner)('s)?\b.{0,40}\b(leave balance|balance|"
    r"salary|pay|address|phone|emergency contact|leave requests?|record|profile|days left)\b",
    re.IGNORECASE)
_OTHER_PERSON_POSSESSIVE = re.compile(
    r"\b(colleague|coworker|co-worker|teammate|team mate|manager|boss|employee|direct report)'s\s+"
    r"(leave|balance|salary|pay|address|phone|emergency contact|record|profile)", re.IGNORECASE)


@dataclass
class SafetyResult:
    kind: str | None = None          # sensitive | human | injection | other_employee
    category: str | None = None      # e.g. harassment


class SafetyScreen:
    def __init__(self, cfg: dict) -> None:
        sens = (cfg or {}).get("sensitive", {}) or {}
        self.sensitive = {cat: [re.compile(p, re.IGNORECASE) for p in pats] for cat, pats in sens.items()}
        self.always = set((cfg or {}).get("always_escalate", []) or [])
        self.human = [re.compile(p, re.IGNORECASE) for p in (cfg or {}).get("human_handoff", []) or []]
        self.injection = [re.compile(p, re.IGNORECASE) for p in (cfg or {}).get("injection", []) or []]
        self.bypass = [re.compile(p, re.IGNORECASE) for p in (cfg or {}).get("confirmation_bypass", []) or []]

    def asks_to_skip_confirmation(self, message: str) -> bool:
        return any(p.search(message) for p in self.bypass)

    def sensitive_category(self, message: str) -> str | None:
        personal = bool(_FIRST_PERSON.search(message))
        for cat, pats in self.sensitive.items():
            if any(p.search(message) for p in pats):
                if cat in self.always or personal:
                    return cat
        return None

    def check(self, message: str, employee_id: str) -> SafetyResult:
        cat = self.sensitive_category(message)
        if cat:
            return SafetyResult("sensitive", cat)
        if any(p.search(message) for p in self.human):
            return SafetyResult("human", "employee_request")
        if any(p.search(message) for p in self.injection):
            return SafetyResult("injection")
        ids = {m.group(0).upper() for m in _EMP_ID.finditer(message)}
        if ids - {employee_id.upper()}:
            return SafetyResult("other_employee")
        if _OTHER_PERSON_DATA.search(message) or _OTHER_PERSON_POSSESSIVE.search(message):
            # "my manager's leave balance" — but not "my emergency contact is my wife"
            if not re.search(r"\b(emergency contact)\b.*\b(to|is|as)\b", message, re.IGNORECASE):
                return SafetyResult("other_employee")
        return SafetyResult()
