"""In-memory conversation state (ADR-003)."""
from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Session:
    session_id: str
    employee_id: str
    profile: dict[str, Any] | None = None
    profile_at: float = 0.0
    flow: str | None = None               # "leave" | "contact" while collecting details
    slots: dict[str, Any] = field(default_factory=dict)
    awaiting: str | None = None           # slot we just asked for
    pending: dict[str, Any] | None = None  # {"type": action type, "payload": {...}}
    history: list[tuple[str, str]] = field(default_factory=list)  # redacted (role, text)
    last_seen: float = field(default_factory=time.time)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def reset_flow(self) -> None:
        self.flow = None
        self.slots = {}
        self.awaiting = None

    def add_history(self, role: str, text: str, keep: int = 8) -> None:
        self.history.append((role, text[:600]))
        del self.history[:-keep]


class SessionStore:
    def __init__(self, ttl_seconds: int = 1800, max_sessions: int = 10000) -> None:
        self.ttl = ttl_seconds
        self.max = max_sessions
        self._data: OrderedDict[str, Session] = OrderedDict()

    def get(self, session_id: str, employee_id: str) -> Session:
        now = time.time()
        s = self._data.get(session_id)
        if s is not None and (now - s.last_seen > self.ttl or s.employee_id != employee_id):
            # Expired, or a different employee on the same session id: never share state.
            s = None
        if s is None:
            s = Session(session_id=session_id, employee_id=employee_id)
            self._data[session_id] = s
        self._data.move_to_end(session_id)
        s.last_seen = now
        while len(self._data) > self.max:
            self._data.popitem(last=False)
        return s

    def __len__(self) -> int:
        return len(self._data)
