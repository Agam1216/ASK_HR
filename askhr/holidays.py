"""Office holiday calendars, parsed from the policy documents themselves.

Used to count working days in leave requests. The documents stay the single
source of truth; tests pin the expected number of entries per office.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

from .documents import read_document

_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], start=1)}
_WEEKDAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
_DMY = re.compile(rf"(\d{{1,2}})\s+([A-Za-z]+)\s+(\d{{4}})\s*\|?\s*({_WEEKDAYS})\s*\|?\s*(.+?)\s*\|?\s*$")
_MDY = re.compile(rf"([A-Za-z]+)\s+(\d{{1,2}}),\s*(\d{{4}})\s*\|?\s*({_WEEKDAYS})\s*\|?\s*(.+?)\s*\|?\s*$")


@dataclass(frozen=True)
class Holiday:
    date: dt.date
    name: str


def parse_holidays(text: str) -> list[Holiday]:
    out: list[Holiday] = []
    for raw in text.splitlines():
        line = raw.strip().strip("|").strip()
        m = _DMY.search(line)
        if m:
            day, month, year, _wd, name = m.groups()
        else:
            m = _MDY.search(line)
            if not m:
                continue
            month, day, year, _wd, name = m.groups()
        mon = _MONTHS.get(month.lower())
        if not mon:
            continue
        out.append(Holiday(dt.date(int(year), mon, int(day)), name.strip(" |")))
    return out


class HolidayCalendar:
    def __init__(self, policies_dir: Path, offices: dict[str, dict]) -> None:
        self.by_office: dict[str, list[Holiday]] = {}
        for office, meta in (offices or {}).items():
            doc = meta.get("holiday_doc")
            path = policies_dir / doc if doc else None
            if path and path.exists():
                self.by_office[office] = parse_holidays(read_document(path))
            else:
                self.by_office[office] = []

    def holidays(self, office: str) -> list[Holiday]:
        return self.by_office.get(office, [])

    def holiday_on(self, office: str, day: dt.date) -> Holiday | None:
        return next((h for h in self.holidays(office) if h.date == day), None)

    def working_days(self, office: str, start: dt.date, end: dt.date) -> tuple[int, list[Holiday]]:
        """Weekdays between start and end inclusive, minus office holidays."""
        days = 0
        skipped: list[Holiday] = []
        d = start
        while d <= end:
            if d.weekday() < 5:
                h = self.holiday_on(office, d)
                if h:
                    skipped.append(h)
                else:
                    days += 1
            d += dt.timedelta(days=1)
        return days, skipped
