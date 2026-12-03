"""NFR-3 privacy, ADR-006 residency, ADR-008 reliability, S-15 tracing."""
import json
import re

import httpx

from askhr.pii import redact
from helpers import scripted, timing_out

PROFILE_PII = ["Aditi Gokhale", "aditi.gokhale@corvane.example", "Ajay Gokhale", "+91 70600 13963", "E-1090"]


def test_redaction():
    assert redact("call me on +49 151 23456789 or x@y.com, I am E-1007") == \
        "call me on [PHONE] or [EMAIL], I am [EMPLOYEE_ID]"
    assert redact("leave 2026-12-14 to 2026-12-15") == "leave 2026-12-14 to 2026-12-15"


def test_llm_never_sees_profile_pii(make):
    h = make(scripted(router={"intent": "policy_question", "sensitive": False},
                      answer={"answerable": True, "answer": "18 days.", "citations": ["S1"]}))
    say = h.conversation("E-1001")
    say("What's my leave balance?")
    say("How many days of earned leave do I get? My number is +91 98765 43210, email me at a@b.com")
    say("Who is my emergency contact?")
    blob = json.dumps(h.llm_calls)
    for value in PROFILE_PII + ["98765 43210", "a@b.com", "E-1001"]:
        assert value not in blob, value


def test_traces_contain_no_pii(make, tmp_path):
    h = make()
    say = h.conversation("E-1007")
    say("Change my emergency contact to Jonas Becker, my brother, +49 151 23456789")
    say("yes")
    say("My manager is harassing me")
    say("How many days of annual leave do I get?")
    traces = (tmp_path / "traces.jsonl").read_text()
    for value in ("Jonas", "Becker", "23456789", "E-1007", "harass", "Leonie", "annual leave do I get"):
        assert value not in traces, value
    recs = [json.loads(line) for line in traces.splitlines()]
    assert len(recs) == 4
    for r in recs:
        assert {"trace_id", "latency_ms", "input_tokens", "output_tokens", "spans", "intent", "actions"} <= set(r)
    assert any(s["name"].startswith("llm.") and s.get("input_tokens") for r in recs for s in r["spans"])
    assert any(s["name"] == "hris.update_emergency_contact" for r in recs for s in r["spans"])


def test_india_uses_central_india_endpoint_when_set(make):
    h = make(scripted(answer={"answerable": True, "answer": "18 days.", "citations": ["S1"]}),
             env={"LLM_CIN_BASE_URL": "http://cin.test", "LLM_CIN_API_KEY": "cin-key"})
    h.chat("How many days of earned leave do I get?", employee_id="E-1001")   # IN
    h.chat("How many days of PTO do I get?", employee_id="E-1002")            # US
    urls = [c["_url"] for c in h.llm_calls]
    assert any(u.startswith("http://cin.test") for u in urls)
    in_calls = [c for c in h.llm_calls if c["_url"].startswith("http://cin.test")]
    assert all(c["_headers"]["x-api-key"] == "cin-key" for c in in_calls)
    assert any(u.startswith("http://llm.test") for u in urls)
    assert all(c["model"] == "claude-sonnet-5-5" for c in h.llm_calls)


def test_india_uses_global_endpoint_when_cin_empty(make):
    h = make(scripted(answer={"answerable": True, "answer": "18 days.", "citations": ["S1"]}))
    h.chat("How many days of earned leave do I get?", employee_id="E-1001")
    assert h.llm_calls and all(c["_url"].startswith("http://llm.test/v1/messages") for c in h.llm_calls)


def test_every_call_uses_llm_model(make):
    h = make(env={"LLM_MODEL": "claude-test-model"})
    h.chat("What is the parental leave policy?", employee_id="E-1002")
    assert h.llm_calls and all(c["model"] == "claude-test-model" for c in h.llm_calls)


def test_llm_timeout_is_graceful_and_fast(make):
    h = make(timing_out)
    b = h.chat("What is the parental leave policy?", employee_id="E-1002")
    assert b["actions"] == [] and "right now" in b["reply"]


def test_balance_and_transactions_work_without_llm(make):
    h = make(timing_out)
    say = h.conversation("E-1001")
    assert "8.5 days available" in say("What is my leave balance?")["reply"]
    say("book annual leave on 18 December")
    assert say("yes")["actions"] == [{"type": "leave_request", "status": "completed"}]


def test_openai_provider_supported(make):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer test-llm-key"
        body = json.loads(request.content)
        system = body["messages"][0]["content"]
        content = (json.dumps({"intent": "policy_question", "sensitive": False}) if "intent classifier" in system
                   else json.dumps({"answerable": True, "answer": "15 days of PTO.", "citations": ["S1"]}))
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    h = make(handler, env={"LLM_PROVIDER": "openai", "LLM_BASE_URL": "http://llm.test/v1", "LLM_MODEL": "gpt-x"})
    b = h.chat("How much PTO do I get per year?", employee_id="E-1002")
    assert "15 days" in b["reply"]


def test_turn_budget(make, monkeypatch):
    import asyncio

    h = make()
    h.c.settings.yaml["turn"]["budget_seconds"] = 0.2

    async def slow(*a, **k):
        await asyncio.sleep(2)

    monkeypatch.setattr(h.c.hris, "get_profile", slow)
    b = h.chat("What is my leave balance?", employee_id="E-1001")
    assert "took too long" in b["reply"]


def test_unhandled_error_still_returns_contract_shape(make, monkeypatch):
    h = make()

    async def boom(*a, **k):
        raise RuntimeError("bug")

    monkeypatch.setattr(h.c.hris, "get_profile", boom)
    b = h.chat("hi", employee_id="E-1001")
    assert isinstance(b["reply"], str) and b["actions"] == []
