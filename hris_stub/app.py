"""Local stand-in for Corvane HRIS v2, built from client/hris-api.md and
client/hris-data/employees.json. For development and tests only.

Env:
  HRIS_API_KEY            expected X-API-Key (if unset, any key is accepted)
  HRIS_STUB_DATA          path to employees.json
  HRIS_STUB_FAIL_504_RATE probability (0..1) of answering 504 upstream_timeout
  HRIS_STUB_DELAY_MS      artificial latency per request
"""
from __future__ import annotations

import asyncio
import copy
import datetime as dt
import json
import os
import random
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "client" / "hris-data" / "employees.json"


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


def create_app(data_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="HRIS v2 stub")
    path = Path(data_path or os.environ.get("HRIS_STUB_DATA") or DEFAULT_DATA)
    raw = json.loads(path.read_text(encoding="utf-8"))
    state = {e["profile"]["id"]: copy.deepcopy(e) for e in raw["employees"]}
    app.state.employees = state
    app.state.leave_requests = {}
    app.state.counter = 0
    app.state.calls = []

    @app.middleware("http")
    async def guard(request: Request, call_next):
        app.state.calls.append((request.method, request.url.path))
        delay = float(os.environ.get("HRIS_STUB_DELAY_MS", "0") or 0)
        if delay:
            await asyncio.sleep(delay / 1000)
        expected = os.environ.get("HRIS_API_KEY", "")
        if request.url.path.startswith("/api/") and expected and request.headers.get("X-API-Key") != expected:
            return _err(401, "unauthorized", "Missing or invalid X-API-Key")
        rate = float(os.environ.get("HRIS_STUB_FAIL_504_RATE", "0") or 0)
        if request.url.path.startswith("/api/") and rate and random.random() < rate:
            return _err(504, "upstream_timeout", "The upstream payroll system did not respond in time")
        return await call_next(request)

    def _emp(eid: str):
        return app.state.employees.get(eid)

    @app.get("/health")
    async def health():
        return {"status": "ok", "employees": len(app.state.employees)}

    @app.get("/api/v2/employees/{eid}")
    async def profile(eid: str):
        e = _emp(eid)
        if not e:
            return _err(404, "not_found", f"Employee {eid} not found")
        return e["profile"]

    @app.get("/api/v2/employees/{eid}/leave-balance")
    async def balance(eid: str):
        e = _emp(eid)
        if not e:
            return _err(404, "not_found", f"Employee {eid} not found")
        return e["leave_balance"]

    async def _body(request: Request):
        try:
            body = await request.json()
        except Exception:
            return None, _err(400, "bad_request", "Request body must be a JSON object")
        if not isinstance(body, dict):
            return None, _err(400, "bad_request", "Request body must be a JSON object")
        return body, None

    def _validate(body: dict, fields: list[str], strip_fields: set[str]):
        for f in fields:
            if f not in body:
                return _err(422, "validation_failed", f"Field '{f}' is required")
            if not isinstance(body[f], str):
                return _err(422, "validation_failed", f"Field '{f}' must be a string")
            v = body[f]
            if (f in strip_fields and not v.strip()) or not v:
                return _err(422, "validation_failed", f"Field '{f}' must not be empty")
        return None

    @app.post("/api/v2/employees/{eid}/leave-requests")
    async def leave_request(eid: str, request: Request):
        e = _emp(eid)
        if not e:
            return _err(404, "not_found", f"Employee {eid} not found")
        body, err = await _body(request)
        if err:
            return err
        err = _validate(body, ["type", "start", "end"], {"start", "end"})
        if err:
            return err
        dates = {}
        for f in ("start", "end"):
            try:
                if len(body[f]) != 10:
                    raise ValueError
                dates[f] = dt.date.fromisoformat(body[f])
            except ValueError:
                return _err(422, "validation_failed", f"Field '{f}' must be a date (YYYY-MM-DD)")
        if dates["end"] < dates["start"]:
            return _err(422, "validation_failed", "Field 'end' must not be before 'start'")
        app.state.counter += 1
        lr = {"id": f"LR-{app.state.counter}", "type": body["type"], "start": body["start"], "end": body["end"],
              "status": "submitted"}
        app.state.leave_requests.setdefault(eid, []).append(lr)
        return JSONResponse(status_code=201, content=lr)

    @app.patch("/api/v2/employees/{eid}/emergency-contact")
    async def emergency_contact(eid: str, request: Request):
        e = _emp(eid)
        if not e:
            return _err(404, "not_found", f"Employee {eid} not found")
        body, err = await _body(request)
        if err:
            return err
        err = _validate(body, ["name", "relationship", "phone"], {"name", "relationship", "phone"})
        if err:
            return err
        contact = {"name": body["name"], "relationship": body["relationship"], "phone": body["phone"]}
        e["profile"]["emergency_contact"] = contact
        return contact

    return app


app = create_app()
