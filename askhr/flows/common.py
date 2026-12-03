from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from ..orchestrator import Components
    from ..sessions import Session

LEAVE = "leave_request"
CONTACT = "emergency_contact_update"
ESCALATION = "hr_escalation"


@dataclass
class TurnResult:
    reply: str
    actions: list[dict[str, str]] = field(default_factory=list)
    intent: str = ""

    def to_response(self) -> dict[str, Any]:
        return {"reply": self.reply, "actions": self.actions}


def action(type_: str, status: str) -> dict[str, str]:
    return {"type": type_, "status": status}


@dataclass
class Ctx:
    c: "Components"
    session: "Session"
    employee_id: str
    profile: dict[str, Any]
    message: str
    redacted: str
    today: dt.date

    @property
    def country(self) -> str:
        return str(self.profile.get("country") or "")

    @property
    def office(self) -> str:
        return str(self.profile.get("office") or "")


def fmt_date(d: dt.date) -> str:
    return d.strftime("%a %d %b %Y").replace(" 0", " ")


def fmt_days(x: float) -> str:
    return f"{x:g} day" + ("" if float(x) == 1 else "s")
