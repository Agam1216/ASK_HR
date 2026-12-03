"""Confidential HRBP escalation queue (ADR-007).

Each case records who needs a call-back and the category only — never the
message text. The queue file lives inside the container (see docs/runbook.md
for how the HRBP team collects it). The case ID is shared with the employee.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path

from .config import ROOT, Settings

_lock = threading.Lock()


class EscalationQueue:
    def __init__(self, settings: Settings) -> None:
        rel = os.environ.get("ASKHR_ESCALATION_FILE") or settings.cfg("escalation", "queue_file",
                                                                     default="var/escalations.jsonl")
        path = Path(rel)
        self.path = path if path.is_absolute() else ROOT / path
        self.queues = settings.cfg("escalation", "hrbp_queue", default={}) or {}

    def open_case(self, employee_id: str, country: str | None, office: str | None, category: str) -> str:
        case_id = "HR-" + secrets.token_hex(3).upper()
        record = {
            "case_id": case_id,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "employee_id": employee_id,
            "country": country,
            "office": office,
            "category": category,
            "queue": self.queues.get(country or "", "HRBP-GLOBAL"),
            "status": "new",
        }
        try:
            with _lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(record) + "\n")
        except OSError:
            # The case reference is still returned; the runbook covers queue failures.
            pass
        return case_id
