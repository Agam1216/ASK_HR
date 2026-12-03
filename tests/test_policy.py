"""S-04..S-07: policy Q&A, citations, refusals, document hygiene."""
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


RECALL = [
    ("US", "How many days of annual leave do I get per year?", "us/annual-pto.md#3.1"),
    ("IN", "How many days of annual leave do I get per year?", "in/annual-leave.md#3.1"),
    ("DE", "How many days of annual leave do I get per year?", "de/urlaub.md#3.1"),
    ("DE", "Is the 2nd of October a holiday?", "de/urlaub.md#8.1"),
    ("US", "Is October 2 a holiday?", "us/holidays-2026.pdf#2"),
    ("US", "What is the parental leave policy?", "us/parental.md#3.1"),
    ("IN", "How long is maternity leave?", "in/maternity-paternity.md#3.1"),
    ("IN", "How many days of paternity leave do I get?", "in/maternity-paternity.md#4.1"),
    ("DE", "How long can I take parental leave and is it paid?", "de/elternzeit.md#3.1"),
    ("DE", "How long can I take parental leave and is it paid?", "de/elternzeit.md#5.1"),
    ("DE", "When do I need a doctor's note if I'm sick?", "de/urlaub.md#6.1"),
    ("DE", "Wie viele Urlaubstage habe ich pro Jahr Anspruch?", "de/urlaub.md#3.1"),
    ("US", "How much unused PTO can I carry over to next year?", "us/annual-pto.md#5.1"),
    ("IN", "Is there a cap on carrying over earned leave?", "in/annual-leave.md#5.1"),
    ("US", "I joined in the middle of the month. How is my PTO for that month calculated?", "us/annual-pto.md#3.2"),
    ("US", "What does the code of conduct say about bullying?", "global/code-of-conduct.pdf#2.1"),
    ("DE", "What does the travel policy say about approving expense reports?", "de/business-travel.md#7.3"),
]


def test_retrieval_recall_for_eval_questions():
    """The section a correct answer needs is in the top 6 sent to the model."""
    r = Retriever(POLICIES, EXCLUDED)
    misses = [(c, q, exp) for c, q, exp in RECALL if exp not in [s.id for s in r.search(q, c, k=6)]]
    assert not misses, misses
