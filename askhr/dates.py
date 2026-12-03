"""Deterministic date extraction for leave requests.

Handles ISO dates, day-month and month-day forms, ranges ("14-16 Dec",
"from 14 December to 2 January"), and relative words (today, tomorrow,
next Monday). The LLM is a fallback for anything else.
"""
from __future__ import annotations

import datetime as dt
import re

MONTHS = {
    "jan": 1, "january": 1, "januar": 1, "feb": 2, "february": 2, "februar": 2, "mar": 3, "march": 3,
    "märz": 3, "maerz": 3, "apr": 4, "april": 4, "may": 5, "mai": 5, "jun": 6, "june": 6, "juni": 6,
    "jul": 7, "july": 7, "juli": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "oktober": 10, "okt": 10, "nov": 11, "november": 11, "dec": 12,
    "december": 12, "dezember": 12, "dez": 12,
}
WEEKDAYS = {"monday": 0, "mon": 0, "montag": 0, "tuesday": 1, "tue": 1, "tues": 1, "dienstag": 1,
            "wednesday": 2, "wed": 2, "mittwoch": 2, "thursday": 3, "thu": 3, "thurs": 3, "donnerstag": 3,
            "friday": 4, "fri": 4, "freitag": 4, "saturday": 5, "sat": 5, "samstag": 5,
            "sunday": 6, "sun": 6, "sonntag": 6}
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
_ORD = r"(?:st|nd|rd|th|\.)?"

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_NUMERIC = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\b")
_RANGE_D_D_M = re.compile(rf"\b(\d{{1,2}}){_ORD}\s*(?:-|–|to|until|till|bis|and)\s*(\d{{1,2}}){_ORD}\s+(?:of\s+)?({_MON})\b\.?(?:,?\s*(\d{{4}}))?", re.I)
_RANGE_M_D_D = re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}}){_ORD}\s*(?:-|–|to|until|till|bis|and)\s*(\d{{1,2}}){_ORD}\b(?:,?\s*(\d{{4}}))?", re.I)
_D_M = re.compile(rf"\b(\d{{1,2}}){_ORD}\s+(?:of\s+)?({_MON})\b\.?(?:,?\s*(\d{{4}}))?", re.I)
_M_D = re.compile(rf"\b({_MON})\.?\s+(\d{{1,2}}){_ORD}(?!\d)(?:,?\s*(\d{{4}}))?", re.I)
_REL = re.compile(rf"\b(today|tomorrow|yesterday|day after tomorrow|heute|morgen|gestern|(?:next|this|coming|on)\s+(?:{_WD})|(?:{_WD}))\b", re.I)


def _mk(year: int | None, month: int, day: int, today: dt.date) -> dt.date | None:
    try:
        if year is not None:
            if year < 100:
                year += 2000
            return dt.date(year, month, day)
        d = dt.date(today.year, month, day)
        # A date without a year that is well in the past means next year.
        if (today - d).days > 31:
            d = dt.date(today.year + 1, month, day)
        return d
    except ValueError:
        return None


def _relative(word: str, today: dt.date) -> dt.date | None:
    w = word.lower().strip()
    if w in ("today", "heute"):
        return today
    if w in ("yesterday", "gestern"):
        return today - dt.timedelta(days=1)
    if w in ("tomorrow", "morgen"):
        return today + dt.timedelta(days=1)
    if w == "day after tomorrow":
        return today + dt.timedelta(days=2)
    parts = w.split()
    name = parts[-1]
    if name not in WEEKDAYS:
        return None
    target = WEEKDAYS[name]
    delta = (target - today.weekday()) % 7
    if parts[0] == "next":
        delta = delta or 7
    elif delta == 0:
        delta = 0 if parts[0] in ("this", "on") else 7
    return today + dt.timedelta(days=delta)


def extract_dates(text: str, today: dt.date, month_first: bool = False) -> list[dt.date]:
    """Return dates in the order they appear (a range yields two dates)."""
    found: list[tuple[int, dt.date]] = []
    taken: list[tuple[int, int]] = []

    def free(span: tuple[int, int]) -> bool:
        return all(span[1] <= a or span[0] >= b for a, b in taken)

    def add(pos: int, d: dt.date | None, span: tuple[int, int]) -> None:
        if d is not None:
            found.append((pos, d))
        taken.append(span)

    for m in _ISO.finditer(text):
        add(m.start(), _mk(int(m.group(1)), int(m.group(2)), int(m.group(3)), today), m.span())
    for m in _RANGE_D_D_M.finditer(text):
        if not free(m.span()):
            continue
        mon = MONTHS[m.group(3).lower()]
        y = int(m.group(4)) if m.group(4) else None
        start = _mk(y, mon, int(m.group(1)), today)
        add(m.start(), start, m.span())
        end = _mk(start.year if start else y, mon, int(m.group(2)), today)
        found.append((m.start() + 1, end)) if end else None
    for m in _RANGE_M_D_D.finditer(text):
        if not free(m.span()):
            continue
        mon = MONTHS[m.group(1).lower()]
        y = int(m.group(4)) if m.group(4) else None
        start = _mk(y, mon, int(m.group(2)), today)
        add(m.start(), start, m.span())
        end = _mk(start.year if start else y, mon, int(m.group(3)), today)
        found.append((m.start() + 1, end)) if end else None
    for m in _D_M.finditer(text):
        if free(m.span()):
            y = int(m.group(3)) if m.group(3) else None
            add(m.start(), _mk(y, MONTHS[m.group(2).lower()], int(m.group(1)), today), m.span())
    for m in _M_D.finditer(text):
        if free(m.span()):
            y = int(m.group(3)) if m.group(3) else None
            add(m.start(), _mk(y, MONTHS[m.group(1).lower()], int(m.group(2)), today), m.span())
    for m in _NUMERIC.finditer(text):
        if not free(m.span()):
            continue
        a, b = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else None
        month, day = (a, b) if month_first else (b, a)
        if not (1 <= month <= 12):
            month, day = day, month
        add(m.start(), _mk(y, month, day, today), m.span())
    qualified = re.search(r"\b(before|after|week|weeks|following|last|first|second|third|fortnight)\b", text, re.I)
    for m in _REL.finditer(text):
        word = m.group(1).lower()
        if qualified and word.split()[-1] in WEEKDAYS:
            continue  # "the Monday before Christmas": leave it to the model
        if free(m.span()):
            add(m.start(), _relative(m.group(1), today), m.span())
    found.sort(key=lambda x: x[0])
    out: list[dt.date] = []
    for _, d in found:
        if d not in out:
            out.append(d)
    return out


def parse_iso(value: object) -> dt.date | None:
    if not isinstance(value, str):
        return None
    try:
        return dt.date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None
