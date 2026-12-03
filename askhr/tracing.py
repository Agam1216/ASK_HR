"""PII-free tracing and metrics (ADR-009).

One trace per /chat turn, written as a JSON line to stdout and, if
ASKHR_TRACE_FILE is set, appended to that file. Traces never contain message
text, replies, names, phone numbers or raw employee IDs.
"""
from __future__ import annotations

import contextvars
import json
import os
import sys
import threading
import time
import uuid
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any

_current: contextvars.ContextVar["Trace | None"] = contextvars.ContextVar("askhr_trace", default=None)


@dataclass
class Span:
    name: str
    start: float
    attrs: dict[str, Any] = field(default_factory=dict)
    duration_ms: float = 0.0
    error: str | None = None

    def end(self, error: str | None = None, **attrs: Any) -> None:
        self.duration_ms = round((time.perf_counter() - self.start) * 1000, 1)
        if error:
            self.error = error
        self.attrs.update(attrs)

    def as_dict(self) -> dict[str, Any]:
        d = {"name": self.name, "duration_ms": self.duration_ms, **self.attrs}
        if self.error:
            d["error"] = self.error
        return d


@dataclass
class Trace:
    trace_id: str
    employee_ref: str
    session_ref: str
    started: float = field(default_factory=time.perf_counter)
    ts: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    spans: list[Span] = field(default_factory=list)
    attrs: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def span(self, name: str, **attrs: Any) -> Span:
        sp = Span(name=name, start=time.perf_counter(), attrs=dict(attrs))
        self.spans.append(sp)
        return sp

    def set(self, **attrs: Any) -> None:
        self.attrs.update(attrs)

    def error(self, kind: str) -> None:
        self.errors.append(kind)

    @property
    def tokens(self) -> tuple[int, int]:
        tin = sum(int(s.attrs.get("input_tokens", 0) or 0) for s in self.spans)
        tout = sum(int(s.attrs.get("output_tokens", 0) or 0) for s in self.spans)
        return tin, tout

    def finish(self, price_in: float, price_out: float) -> dict[str, Any]:
        tin, tout = self.tokens
        record = {
            "type": "askhr.trace",
            "trace_id": self.trace_id,
            "ts": self.ts,
            "employee_ref": self.employee_ref,
            "session_ref": self.session_ref,
            "latency_ms": round((time.perf_counter() - self.started) * 1000, 1),
            "llm_calls": sum(1 for s in self.spans if s.name.startswith("llm.")),
            "input_tokens": tin,
            "output_tokens": tout,
            "est_cost_usd": round(tin / 1e6 * price_in + tout / 1e6 * price_out, 6),
            "errors": self.errors + [f"{sp.name}:{sp.error}" for sp in self.spans if sp.error],
            **self.attrs,
            "spans": [s.as_dict() for s in self.spans],
        }
        return record


def start_trace(employee_ref: str, session_ref: str) -> Trace:
    t = Trace(trace_id=uuid.uuid4().hex[:16], employee_ref=employee_ref, session_ref=session_ref)
    _current.set(t)
    return t


def current() -> Trace | None:
    return _current.get()


class _NullSpan(Span):
    def __init__(self) -> None:
        super().__init__(name="null", start=time.perf_counter())


def span(name: str, **attrs: Any) -> Span:
    t = current()
    return t.span(name, **attrs) if t else _NullSpan()


class Metrics:
    """In-process aggregates for /metrics (no PII)."""

    def __init__(self, keep: int = 2000) -> None:
        self._lock = threading.Lock()
        self.latencies: deque[float] = deque(maxlen=keep)
        self.turns = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost = 0.0
        self.errors: Counter[str] = Counter()
        self.intents: Counter[str] = Counter()
        self.actions: Counter[str] = Counter()
        self.recent: deque[dict[str, Any]] = deque(maxlen=200)

    def record(self, rec: dict[str, Any]) -> None:
        with self._lock:
            self.turns += 1
            self.latencies.append(rec["latency_ms"])
            self.input_tokens += rec["input_tokens"]
            self.output_tokens += rec["output_tokens"]
            self.cost += rec["est_cost_usd"]
            for e in rec["errors"]:
                self.errors[e] += 1
            if rec.get("intent"):
                self.intents[rec["intent"]] += 1
            for a in rec.get("actions", []):
                self.actions[f"{a['type']}:{a['status']}"] += 1
            self.recent.append(rec)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            lat = sorted(self.latencies)

            def pct(p: float) -> float | None:
                if not lat:
                    return None
                return lat[min(len(lat) - 1, int(round(p * (len(lat) - 1))))]

            return {
                "turns": self.turns,
                "latency_ms": {"p50": pct(0.5), "p95": pct(0.95), "max": lat[-1] if lat else None},
                "tokens": {"input": self.input_tokens, "output": self.output_tokens},
                "est_cost_usd": round(self.cost, 4),
                "errors": dict(self.errors),
                "intents": dict(self.intents),
                "actions": dict(self.actions),
            }


METRICS = Metrics()
_file_lock = threading.Lock()


def emit(rec: dict[str, Any]) -> None:
    METRICS.record(rec)
    line = json.dumps(rec, separators=(",", ":"))
    print(line, file=sys.stdout, flush=True)
    path = os.environ.get("ASKHR_TRACE_FILE")
    if path:
        with _file_lock, open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
