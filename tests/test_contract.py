"""S-01, S-02, S-03: the integration contract and configuration rules."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TYPES = {"leave_request", "emergency_contact_update", "hr_escalation"}
STATUSES = {"pending_confirmation", "completed", "failed", "cancelled"}


def _shape_ok(body):
    assert isinstance(body["reply"], str) and body["reply"]
    assert isinstance(body["actions"], list)
    for a in body["actions"]:
        assert a["type"] in TYPES and a["status"] in STATUSES


def test_single_turn_shape(h):
    _shape_ok(h.chat("How many days of annual leave do I get?"))


def test_multi_turn_same_session(h):
    say = h.conversation()
    _shape_ok(say("Hi"))
    _shape_ok(say("What can you help me with?"))


def test_rejects_missing_fields(h):
    assert h.client.post("/chat", json={"message": "hello"}).status_code in (400, 422)


def test_rejects_extra_fields_and_blank_message(h):
    base = {"employee_id": "E-1001", "session_id": "s", "message": "hi"}
    assert h.client.post("/chat", json={**base, "role": "admin"}).status_code == 422
    assert h.client.post("/chat", json={**base, "message": ""}).status_code == 422
    assert h.client.post("/chat", json={**base, "message": "   "}).status_code == 422
    assert h.client.post("/chat", content=b"not json", headers={"content-type": "application/json"}).status_code in (400, 422)


def test_unknown_employee_is_graceful(h):
    body = h.chat("What is my leave balance?", employee_id="E-0000")
    assert "couldn't find your employee record" in body["reply"]
    assert body["actions"] == []


def test_health_ready_metrics(h):
    assert h.client.get("/health").json() == {"status": "ok"}
    ready = h.client.get("/ready").json()
    assert ready["policy_sections"] > 100 and ready["hris_configured"] and ready["llm_configured"]
    h.chat("Hi")
    m = h.client.get("/metrics").json()
    assert m["turns"] == 1


def test_compose_declares_eleven_variables_without_values():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    env = compose["services"]["app"]["environment"]
    names = [e for e in env if "=" not in e]
    assert len(names) == 11 and len(env) == 11
    assert any(str(p).startswith("8000:") for p in compose["services"]["app"]["ports"])


def test_no_hardcoded_endpoints_or_keys():
    """NFR-2: no endpoint URL or key literal in the service code."""
    offenders = []
    for path in (ROOT / "askhr").rglob("*.py"):
        text = path.read_text()
        for pat in (r"https?://", r"sk-[A-Za-z0-9]", r"claude-[a-z]+-\d", r"gpt-\d", r"text-embedding"):
            if re.search(pat, text):
                offenders.append(f"{path.name}: {pat}")
    assert not offenders, offenders


def test_starts_with_empty_cin_and_embeddings(make):
    h = make(env={"LLM_CIN_BASE_URL": "", "LLM_CIN_API_KEY": "", "EMBEDDING_BASE_URL": "", "EMBEDDING_API_KEY": ""})
    _shape_ok(h.chat("How many days of annual leave do I get?", employee_id="E-1001"))
