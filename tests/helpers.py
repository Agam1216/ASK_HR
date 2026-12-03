"""Scripted LLM handlers for tests."""
from __future__ import annotations

import json

import httpx

from conftest import anthropic_reply


def scripted(router: dict | None = None, answer: dict | None = None, dates: dict | None = None):
    """An Anthropic-compatible handler that returns fixed JSON per task."""
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        system = body.get("system", "")
        if "intent classifier" in system:
            return anthropic_reply(router or {"intent": "policy_question", "sensitive": False})
        if "extract leave dates" in system:
            return anthropic_reply(dates or {"start_date": None, "end_date": None, "topic_change": False})
        return anthropic_reply(answer or {"answerable": False, "answer": "", "citations": []})
    return handler


def failing(status: int = 529):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"type": "error"})
    return handler


def timing_out(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("simulated", request=request)
