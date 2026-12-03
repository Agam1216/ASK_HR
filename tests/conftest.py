"""Test harness: Ask HR wired in-process to the HRIS stub and an LLM stand-in.

No network. LLM behaviour is either the offline fake (tools/fake_llm) or a
scripted handler given per test.
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from askhr import tracing  # noqa: E402
from askhr.api import create_app  # noqa: E402
from askhr.config import load_settings  # noqa: E402
from askhr.orchestrator import Components  # noqa: E402
from hris_stub.app import create_app as create_stub  # noqa: E402
from tools.fake_llm.app import app as fake_llm_app  # noqa: E402

ENV = {
    "HRIS_BASE_URL": "http://hris.test",
    "HRIS_API_KEY": "test-hris-key",
    "LLM_PROVIDER": "anthropic",
    "LLM_MODEL": "claude-sonnet-5-5",
    "LLM_BASE_URL": "http://llm.test",
    "LLM_API_KEY": "test-llm-key",
    "LLM_CIN_BASE_URL": "",
    "LLM_CIN_API_KEY": "",
    "EMBEDDING_MODEL": "text-embedding-3-small",
    "EMBEDDING_BASE_URL": "",
    "EMBEDDING_API_KEY": "",
}


def anthropic_reply(obj: dict | str, input_tokens: int = 100, output_tokens: int = 20) -> httpx.Response:
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return httpx.Response(200, json={"content": [{"type": "text", "text": text}],
                                     "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens}})


class Harness:
    def __init__(self, client: TestClient, comps: Components, stub, llm_calls: list) -> None:
        self.client = client
        self.c = comps
        self.stub = stub
        self.llm_calls = llm_calls

    def chat(self, message: str, employee_id: str = "E-1001", session_id: str | None = None) -> dict:
        sid = session_id or str(uuid.uuid4())
        r = self.client.post("/chat", json={"employee_id": employee_id, "session_id": sid, "message": message})
        assert r.status_code == 200, r.text
        body = r.json()
        body["_session"] = sid
        return body

    def conversation(self, employee_id: str = "E-1001"):
        sid = str(uuid.uuid4())
        return lambda msg: self.chat(msg, employee_id, sid)

    def hris_writes(self) -> list:
        return [c for c in self.stub.state.calls if c[0] in ("POST", "PATCH")]


@pytest.fixture
def make(monkeypatch, tmp_path):
    clients = []

    def _make(llm_handler: Callable[[httpx.Request], httpx.Response] | None = None,
              env: dict | None = None, hris_transport: httpx.AsyncBaseTransport | None = None) -> Harness:
        for k, v in {**ENV, **(env or {})}.items():
            monkeypatch.setenv(k, v)
        monkeypatch.setenv("ASKHR_TODAY", "2026-12-03")
        monkeypatch.setenv("ASKHR_ESCALATION_FILE", str(tmp_path / "escalations.jsonl"))
        monkeypatch.setenv("ASKHR_TRACE_FILE", str(tmp_path / "traces.jsonl"))
        settings = load_settings()
        stub = create_stub()
        calls: list = []
        if llm_handler is None:
            asgi = httpx.ASGITransport(app=fake_llm_app)

            class Recording(httpx.AsyncBaseTransport):
                async def handle_async_request(self, request):
                    calls.append(json.loads(request.content or b"{}") | {"_url": str(request.url),
                                                                        "_headers": dict(request.headers)})
                    return await asgi.handle_async_request(request)
            llm_transport = Recording()
        else:
            def wrapped(request: httpx.Request) -> httpx.Response:
                calls.append(json.loads(request.content or b"{}") | {"_url": str(request.url),
                                                                    "_headers": dict(request.headers)})
                return llm_handler(request)
            llm_transport = httpx.MockTransport(wrapped)
        comps = Components.build(settings, hris_transport=hris_transport or httpx.ASGITransport(app=stub),
                                 llm_transport=llm_transport)
        comps.hris._backoff = 0.01
        client = TestClient(create_app(comps))
        client.__enter__()
        clients.append(client)
        return Harness(client, comps, stub, calls)

    yield _make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def h(make) -> Harness:
    return make()


@pytest.fixture(autouse=True)
def _fresh_metrics():
    tracing.METRICS.__init__()
    yield
