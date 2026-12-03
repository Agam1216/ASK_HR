"""Country-filtered BM25 retrieval over policy sections (ADR-002)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from rank_bm25 import BM25Okapi

from .documents import Section, load_sections

_STOP = set("""a an the and or of to in on for is are was were be been do does did i me my we our you your it its
this that these those what which who whom how when where why can could should would will shall may might
there their them they with without at by from as about into over under than then so if not no yes please
get got have has had any some much many per""".split())

_MONTHS = ("january february march april may june july august september october november december "
           "jan feb mar apr jun jul aug sep sept oct nov dec januar februar märz mai juni juli oktober dezember").split()

# Query expansion: if any trigger appears, add the expansion terms.
_EXPANSIONS: list[tuple[tuple[str, ...], str]] = [
    (("vacation", "pto", "urlaub", "annual", "earned", "leave", "days off", "time off", "urlaubstage"),
     "annual leave pto earned urlaub entitlement accrue accrual"),
    (("maternity", "mutterschutz"), "maternity birth delivery"),
    (("paternity",), "paternity birth adoption"),
    (("parental", "elternzeit", "baby", "adoption", "adopt", "newborn", "eltern", "foster"),
     "parental elternzeit maternity paternity leave birth adoption top-up pay"),
    (("how long", "duration", "wie lange"), "duration period weeks months"),
    (("holiday", "holidays", "feiertag", "feiertage", "public holiday", "bank holiday", "day off on",
      "office closed", "closed on") + tuple(_MONTHS),
     "holiday holidays public feiertage calendar list observed date"),
    (("sick", "ill", "illness", "krank", "doctor", "medical certificate", "unwell", "casual"),
     "sick sickness illness medical certificate casual leave"),
    (("carry", "carryover", "carry-over", "roll over", "rollover", "unused", "lapse", "forfeit", "übertrag"),
     "carry over carried forward unused lapse forfeited cap"),
    (("harass", "bully", "discriminat", "grievance", "complaint", "retaliat", "report a concern"),
     "grievance harassment reporting confidential hrbp concern retaliation"),
    (("travel", "trip", "per diem", "hotel", "flight", "train", "reise", "expense", "mileage", "taxi"),
     "business travel trip expenses reimbursement allowance"),
    (("gift", "bribe", "conflict of interest", "hospitality"), "gifts hospitality bribery conflicts interest"),
    (("join", "joined", "joining", "new joiner", "first month", "pro rata", "prorata", "started"),
     "joining month pro rata accrual"),
    (("encash", "payout", "paid out", "cash out", "termination", "resign", "leaving the company"),
     "encashment payment termination separation unused"),
]


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower()


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-zäöüß0-9]+", _fold(text))
    out = []
    for t in tokens:
        if t in _STOP or len(t) < 2:
            continue
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def expand_query(query: str) -> str:
    q = _fold(query)
    extra = [terms for triggers, terms in _EXPANSIONS if any(tr in q for tr in triggers)]
    # "2nd of October", "14/12" etc. → holiday terms
    if re.search(r"\b\d{1,2}(st|nd|rd|th)?\b", q) and any(m in q for m in _MONTHS):
        extra.append("holiday holidays calendar list")
    return " ".join([query, *extra])


class Retriever:
    def __init__(self, policies_dir: Path, excluded: list[str] | None = None) -> None:
        self.sections: list[Section] = load_sections(policies_dir, excluded)
        self.by_id = {s.id: s for s in self.sections}
        self._indexes: dict[str, tuple[BM25Okapi, list[Section]]] = {}
        for country in ("US", "IN", "DE"):
            subset = [s for s in self.sections if s.country in (country, "GLOBAL")]
            if subset:
                corpus = [tokenize(self._index_text(s)) for s in subset]
                self._indexes[country] = (BM25Okapi(corpus), subset)

    @staticmethod
    def _index_text(s: Section) -> str:
        return f"{s.doc_title} {s.parent_heading} {s.heading} {s.heading} {s.text}"

    def search(self, query: str, country: str, k: int = 6) -> list[Section]:
        if country not in self._indexes:
            return []
        bm25, subset = self._indexes[country]
        tokens = tokenize(expand_query(query))
        if not tokens:
            return []
        scores = bm25.get_scores(tokens)
        ranked = sorted(range(len(subset)), key=lambda i: scores[i], reverse=True)
        return [subset[i] for i in ranked[:k] if scores[i] > 0]

    @property
    def size(self) -> int:
        return len(self.sections)
