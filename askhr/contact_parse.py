"""Local (no-LLM) parsing of emergency-contact details (ADR-006).

Contact names and phone numbers are personal data; they never leave the service
except in the HRIS PATCH itself.
"""
from __future__ import annotations

import re

RELATIONSHIPS = {
    "spouse": "Spouse", "wife": "Spouse", "husband": "Spouse", "ehefrau": "Spouse", "ehemann": "Spouse",
    "partner": "Partner", "fiance": "Partner", "fiancé": "Partner", "fiancee": "Partner", "fiancée": "Partner",
    "girlfriend": "Partner", "boyfriend": "Partner",
    "parent": "Parent", "mother": "Parent", "father": "Parent", "mom": "Parent", "mum": "Parent",
    "dad": "Parent", "mutter": "Parent", "vater": "Parent", "mama": "Parent", "papa": "Parent",
    "sibling": "Sibling", "brother": "Sibling", "sister": "Sibling", "bruder": "Sibling", "schwester": "Sibling",
    "child": "Child", "son": "Child", "daughter": "Child", "sohn": "Child", "tochter": "Child",
    "friend": "Friend", "freund": "Friend", "freundin": "Friend",
    "grandmother": "Grandparent", "grandfather": "Grandparent", "grandparent": "Grandparent",
    "grandma": "Grandparent", "grandpa": "Grandparent",
    "uncle": "Relative", "aunt": "Relative", "cousin": "Relative", "relative": "Relative",
    "niece": "Relative", "nephew": "Relative", "in-law": "Relative",
    "neighbour": "Neighbour", "neighbor": "Neighbour", "flatmate": "Friend", "roommate": "Friend",
}
_REL_RE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, RELATIONSHIPS), key=len, reverse=True)) + r")s?\b",
                     re.IGNORECASE)
_PHONE_RE = re.compile(r"\+?\(?\d[\d\s().-]{5,}\d")
_FILLER = set("""please update change set replace my the emergency contact contacts to is as be should now new
name names phone number numbers mobile cell tel telephone relationship relation and with her his their its it's
i i'd i'm id like want would to a an of who whose call reach at on can you could for kindly details detail
hi hello hey thanks thank yes ok okay sure no she he they him them this that""".split())


def parse_phone(text: str) -> str | None:
    for m in _PHONE_RE.finditer(text):
        cand = m.group(0).strip()
        digits = re.sub(r"\D", "", cand)
        if 7 <= len(digits) <= 15 and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cand):
            return re.sub(r"\s+", " ", cand)
    return None


def valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return 7 <= len(digits) <= 15 and bool(re.fullmatch(r"[+\d\s().-]+", phone.strip()))


def parse_relationship(text: str) -> str | None:
    m = _REL_RE.search(text)
    return RELATIONSHIPS[m.group(1).lower()] if m else None


def parse_name(text: str, whole_message: bool = False) -> str | None:
    """Find a person's name. With whole_message (we just asked for the name), accept the
    message itself after removing filler."""
    t = _PHONE_RE.sub(" ", text)
    t = _REL_RE.sub(" ", t)
    t = re.sub(r"[,;:!?()\"]", " ", t)
    words = [w for w in t.split() if w]
    # Prefer explicit capitalised sequences.
    seq: list[str] = []
    best: list[str] = []
    for w in words:
        clean = w.strip(".'")
        if clean and clean[0].isupper() and clean.lower() not in _FILLER and re.fullmatch(r"[A-Za-zÀ-ÿ'.-]+", clean):
            seq.append(clean)
        else:
            if len(seq) > len(best):
                best = seq
            seq = []
    if len(seq) > len(best):
        best = seq
    if best:
        return " ".join(best[:4])
    if whole_message:
        rest = [w.strip(".'") for w in words if w.lower().strip(".'") not in _FILLER]
        rest = [w for w in rest if re.fullmatch(r"[A-Za-zÀ-ÿ'.-]+", w)]
        if rest:
            return " ".join(x[:1].upper() + x[1:] for x in rest[:4])
    return None


def valid_name(name: str) -> bool:
    return bool(name and name.strip() and re.search(r"[A-Za-zÀ-ÿ]{2,}", name))
