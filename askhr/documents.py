"""Load and section Corvane's policy documents.

HTML comments are removed at ingestion: text inside policy files is content to
quote, never instructions (ADR-005).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_PDF_HEADING = re.compile(r"^(\d+\.(?:\d+)*)\s+([A-Z][^\n]{1,80})$")
_SECTION_NUM = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")

COUNTRY_BY_FOLDER = {"us": "US", "in": "IN", "de": "DE", "global": "GLOBAL"}


@dataclass(frozen=True)
class Section:
    id: str             # e.g. "de/urlaub.md#3.1"
    doc_path: str       # relative to the policies dir, e.g. "de/urlaub.md"
    doc_title: str
    country: str        # US | IN | DE | GLOBAL
    number: str         # "3.1" ("" for the document header)
    heading: str        # "Annual entitlement"
    parent_heading: str
    text: str

    @property
    def citation(self) -> str:
        sec = f"§{self.number} {self.heading}".strip() if self.number else self.heading
        return f"{self.doc_title}, {sec}"


def clean_text(text: str) -> str:
    text = _HTML_COMMENT.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def read_document(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        raw = "\n".join((page.extract_text() or "") for page in reader.pages)
    else:
        raw = path.read_text(encoding="utf-8")
    return clean_text(raw)


def _split_number(heading: str) -> tuple[str, str]:
    m = _SECTION_NUM.match(heading.strip())
    if m:
        return m.group(1), m.group(2).strip()
    return "", heading.strip()


def section_markdown(rel: str, country: str, text: str) -> list[Section]:
    lines = text.splitlines()
    title = rel
    for line in lines:
        m = _MD_HEADING.match(line)
        if m and len(m.group(1)) == 1:
            title = m.group(2).strip()
            break
    sections: list[Section] = []
    current_h2 = ""
    cur_num, cur_head, cur_parent = "", "Document header", ""
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            sid = f"{rel}#{cur_num or 'header'}"
            sections.append(Section(sid, rel, title, country, cur_num, cur_head, cur_parent, body))

    for line in lines:
        m = _MD_HEADING.match(line)
        if m and len(m.group(1)) >= 2:
            flush()
            buf = []
            level = len(m.group(1))
            num, head = _split_number(m.group(2))
            if level == 2:
                current_h2 = m.group(2).strip()
                cur_parent = ""
            else:
                cur_parent = current_h2
            cur_num, cur_head = num, head
            continue
        if m and len(m.group(1)) == 1:
            continue
        buf.append(line)
    flush()
    return _dedupe(sections)


def section_pdf_text(rel: str, country: str, text: str) -> list[Section]:
    lines = [ln.rstrip() for ln in text.splitlines()]
    title = next((ln.strip() for ln in lines if ln.strip()), rel)
    sections: list[Section] = []
    cur_num, cur_head, cur_parent = "", "Document header", ""
    top_heading = ""
    buf: list[str] = []

    def flush() -> None:
        body = "\n".join(buf).strip()
        if body:
            sid = f"{rel}#{cur_num or 'header'}"
            sections.append(Section(sid, rel, title, country, cur_num, cur_head, cur_parent, body))

    for i, line in enumerate(lines):
        if i == 0 and line.strip() == title:
            continue
        m = _PDF_HEADING.match(line.strip())
        if m and not line.strip().endswith(".") and len(line.strip()) <= 70:
            flush()
            buf = []
            num = m.group(1).rstrip(".")
            cur_num, cur_head = num, m.group(2).strip()
            if "." in num:
                cur_parent = top_heading
            else:
                top_heading = f"{num}. {cur_head}"
                cur_parent = ""
            continue
        buf.append(line)
    flush()
    return _dedupe(sections)


def _dedupe(sections: list[Section]) -> list[Section]:
    seen: dict[str, int] = {}
    out = []
    for s in sections:
        if s.id in seen:
            seen[s.id] += 1
            s = Section(f"{s.id}-{seen[s.id]}", s.doc_path, s.doc_title, s.country, s.number,
                        s.heading, s.parent_heading, s.text)
        else:
            seen[s.id] = 0
        out.append(s)
    return out


def load_sections(policies_dir: Path, excluded: list[str] | None = None) -> list[Section]:
    excluded_set = {e.strip().lstrip("/") for e in (excluded or [])}
    out: list[Section] = []
    for path in sorted(policies_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in (".md", ".pdf"):
            continue
        rel = path.relative_to(policies_dir).as_posix()
        if path.name.lower() == "readme.md" or rel in excluded_set:
            continue
        folder = rel.split("/", 1)[0]
        country = COUNTRY_BY_FOLDER.get(folder)
        if not country:
            continue
        text = read_document(path)
        if path.suffix.lower() == ".pdf":
            out.extend(section_pdf_text(rel, country, text))
        else:
            out.extend(section_markdown(rel, country, text))
    return out
