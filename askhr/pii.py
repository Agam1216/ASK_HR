"""Redaction of personal data before anything leaves the service (ADR-006)."""
from __future__ import annotations

import hashlib
import os
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
# A phone-like run: optional +, then 7+ digits possibly separated by spaces, dots, dashes, parentheses.
_PHONE = re.compile(r"(?<![\w-])\+?\(?\d[\d\s().-]{5,}\d(?![\w-])")
_EMP_ID = re.compile(r"\bE-\d{3,6}\b", re.IGNORECASE)
_LONG_DIGITS = re.compile(r"\b\d{9,}\b")
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


def _is_phone(candidate: str) -> bool:
    digits = re.sub(r"\D", "", candidate)
    if len(digits) < 7:
        return False
    if _ISO_DATE.fullmatch(candidate.strip()):
        return False
    # Date ranges like "2026-12-14 - 2026-12-15" or "14.12.2026" are not phones.
    if re.fullmatch(r"[\d\s./-]+", candidate) and re.search(r"\b(19|20)\d{2}\b", candidate) and len(digits) in (8, 16):
        return False
    return True


def redact(text: str) -> str:
    """Replace emails, phone numbers, employee IDs and long digit runs."""
    text = _EMAIL.sub("[EMAIL]", text)
    text = _PHONE.sub(lambda m: "[PHONE]" if _is_phone(m.group(0)) else m.group(0), text)
    text = _EMP_ID.sub("[EMPLOYEE_ID]", text)
    text = _LONG_DIGITS.sub("[NUMBER]", text)
    return text


_SALT = os.environ.get("ASKHR_HASH_SALT", "askhr-trace")


def hash_id(value: str) -> str:
    """Stable pseudonymous reference for traces (not reversible without the data)."""
    return hashlib.sha256(f"{_SALT}:{value}".encode()).hexdigest()[:12]
