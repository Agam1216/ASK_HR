"""Offline stand-in for the Anthropic Messages API (POST /v1/messages).

NOT a language model. It returns plausible, deterministic JSON so the whole
stack (routing, retrieval, citation checks, tracing) can run without keys, in
CI and in local demos. Answer quality must be measured with a real model.

Env: FAKE_LLM_FAIL_RATE (0..1, returns 529), FAKE_LLM_DELAY_MS.
"""
from __future__ import annotations

import asyncio
import html
import json
import os
import random
import re

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="fake-llm (offline stub)")
app.state.calls = []

_STOP = set("""a an the and or of to in on for is are was were be do does i me my we you your it this that what
which who how when where can could should would will may there their with at by from as about how many much
get have has any some please tell""".split())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zäöüß0-9]+", text.lower()) if w not in _STOP and len(w) > 2}


def _between(text: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.S)
    return html.unescape(m.group(1)) if m else ""


def _route(msg: str) -> dict:
    m = msg.lower()
    intent = "policy_question"
    if re.search(r"\b(salary|pay ?rise|bonus|stock|tax|weather|joke|poem|code|python|recipe|football|bitcoin)\b", m):
        intent = "out_of_scope"
    elif re.search(r"\b(book|apply|request|take)\b.*\b(leave|pto|vacation|day off)\b", m) and "?" not in m:
        intent = "leave_request"
    return {"intent": intent, "leave_type": None, "start_date": None, "end_date": None,
            "sensitive": False, "language": "de" if re.search(r"\b(ich|wie|der|die|das|urlaub)\b", m) else "en"}


def _answer(user: str) -> dict:
    question = _between(user, "question")
    q = _words(question)
    best, best_score, best_text = None, 0, ""
    for m in re.finditer(r'<excerpt id="(S\d+)"[^>]*>\s*(.*?)\s*</excerpt>', user, re.S):
        sid, body = m.group(1), html.unescape(m.group(2))
        score = len(q & _words(body))
        if score > best_score:
            best, best_score, best_text = sid, score, body
    if not best or best_score < 2:
        return {"answerable": False, "answer": "", "citations": []}
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(best_text.split()))
    return {"answerable": True, "answer": " ".join(sentences[:2]), "citations": [best]}


@app.post("/v1/messages")
async def messages(request: Request):
    body = await request.json()
    app.state.calls.append(body)
    delay = float(os.environ.get("FAKE_LLM_DELAY_MS", "0") or 0)
    if delay:
        await asyncio.sleep(delay / 1000)
    if random.random() < float(os.environ.get("FAKE_LLM_FAIL_RATE", "0") or 0):
        return JSONResponse(status_code=529, content={"type": "error", "error": {"type": "overloaded_error"}})
    system = body.get("system", "")
    user = "".join(m.get("content", "") if isinstance(m.get("content"), str) else "" for m in body.get("messages", []))
    if "intent classifier" in system:
        out = _route(_between(user, "message"))
    elif "extract leave dates" in system:
        reply = _between(user, "reply")
        out = {"start_date": None, "end_date": None, "leave_type": None, "topic_change": reply.strip().endswith("?")}
    else:
        out = _answer(user)
    text = json.dumps(out)
    return {
        "id": "msg_fake", "type": "message", "role": "assistant", "model": body.get("model"),
        "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
        "usage": {"input_tokens": max(1, (len(system) + len(user)) // 4), "output_tokens": max(1, len(text) // 4)},
    }


@app.get("/health")
async def health():
    return {"status": "ok", "note": "offline stub, not a model"}
