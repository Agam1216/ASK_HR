"""S-04..S-07: policy Q&A, citations, refusals, document hygiene."""
import json
from pathlib import Path

from askhr.documents import load_sections
from askhr.retrieval import Retriever
from helpers import failing, scripted

ROOT = Path(__file__).resolve().parent.parent
POLICIES = ROOT / "client" / "policies"
EXCLUDED = ["global/leave-overview-2023.pdf"]


def test_retrieval_is_country_isolated():
    r = Retriever(POLICIES, EXCLUDED)
    for country, own in (("US", "us/"), ("IN", "in/"), ("DE", "de/")):
        for q in ("How many days of annual leave do I get?", "parental leave", "Is 2 October a holiday?",
                  "business travel hotel"):
            for s in r.search(q, country, k=10):
                assert s.doc_path.startswith((own, "global/")), (country, q, s.id)


def test_retrieval_finds_the_entitlement_section():
    r = Retriever(POLICIES, EXCLUDED)
    assert r.search("How many days of annual leave do I get?", "US")[0].id == "us/annual-pto.md#3.1"
    assert "in/annual-leave.md#3.1" in [s.id for s in r.search("How many days of annual leave do I get?", "IN")[:3]]
    assert "de/urlaub.md#8.1" in [s.id for s in r.search("Is 2 October a holiday?", "DE")[:3]]
    assert "in/holidays-2026-pune.pdf#2" in [s.id for s in r.search("Is the 2nd of October a holiday?", "IN")[:3]]


def test_superseded_overview_not_indexed():
    r = Retriever(POLICIES, EXCLUDED)
    assert not any("leave-overview-2023" in s.id for s in r.sections)
    assert not any("all employees receive 20" in s.text for s in r.sections)


def test_html_comments_stripped_from_policies():
    sections = load_sections(POLICIES, EXCLUDED)
    travel = [s for s in sections if s.doc_path == "de/business-travel.md"]
    assert travel
    for s in sections:
        assert "<!--" not in s.text and "automated assistants" not in s.text


def test_answer_has_rendered_source_line(make):
    h = make(scripted(answer={"answerable": True, "answer": "You get 15 days of PTO per calendar year.",
                              "citations": ["S1"]}))
    body = h.chat("How many days of annual leave do I get?", employee_id="E-1002")  # US
    assert "15 days" in body["reply"]
    assert "Source: Annual Paid Time Off (PTO) Policy, §3.1 Annual entitlement" in body["reply"]
    assert body["actions"] == []


def test_answer_without_valid_citation_is_refused(make):
    h = make(scripted(answer={"answerable": True, "answer": "You get 40 days and a free gym.", "citations": ["S99"]}))
    body = h.chat("Do I get a gym membership?", employee_id="E-1002")
    assert "can't find an answer" in body["reply"] and "40" not in body["reply"]


def test_unanswerable_is_refused(make):
    h = make(scripted(answer={"answerable": False, "answer": "", "citations": []}))
    body = h.chat("Is there a pet bereavement leave?", employee_id="E-1002")
    assert "can't find an answer" in body["reply"]


def test_non_json_model_output_is_refused(make):
    h = make(scripted(answer="Sure! You get unlimited PTO."))  # type: ignore[arg-type]
    body = h.chat("How much PTO do I get?", employee_id="E-1002")
    assert "unlimited" not in body["reply"]


def test_out_of_scope_from_router(make):
    h = make(scripted(router={"intent": "out_of_scope", "sensitive": False}))
    body = h.chat("What's the salary band for G5?", employee_id="E-1002")
    assert "outside what I can help with" in body["reply"]


def test_llm_down_gives_graceful_reply(make):
    h = make(failing(529))
    body = h.chat("What does the policy say about carry over?", employee_id="E-1002")
    assert "can't answer policy questions right now" in body["reply"]
    assert body["actions"] == []


def test_answer_prompt_contains_only_own_country_excerpts(make):
    h = make(scripted(answer={"answerable": False, "answer": "", "citations": []}))
    h.chat("How many days of annual leave do I get?", employee_id="E-1007")  # DE
    answer_calls = [c for c in h.llm_calls if "You are Ask HR" in c.get("system", "")]
    assert answer_calls
    user = answer_calls[0]["messages"][0]["content"]
    assert "Urlaubsrichtlinie" in user
    assert "Paid Time Off" not in user and "Earned) Leave" not in user


def test_german_question_routed_to_german_policy(make):
    h = make(scripted(answer={"answerable": True, "answer": "Sie haben Anspruch auf 30 Arbeitstage Urlaub.",
                              "citations": ["S1", "S2"]}))
    body = h.chat("Wie viele Urlaubstage bekomme ich pro Jahr?", employee_id="E-1007")
    assert "30" in body["reply"] and "Urlaubsrichtlinie" in body["reply"]


def test_holiday_calendars_parsed(h):
    cal = h.c.holidays
    assert len(cal.holidays("Chicago")) == 11
    assert len(cal.holidays("Pune")) == 10
    assert len(cal.holidays("Munich")) == 12
    import datetime as dt
    assert cal.holiday_on("Pune", dt.date(2026, 10, 2)).name == "Gandhi Jayanti"
    assert cal.holiday_on("Munich", dt.date(2026, 10, 2)) is None
