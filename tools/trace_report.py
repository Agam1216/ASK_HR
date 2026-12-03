"""Summarise Ask HR trace lines (JSON, one per turn) into a Markdown snapshot.

  python tools/trace_report.py traces.jsonl > evidence/tracing-snapshot.md

Input is the service's stdout (non-trace lines are ignored) or ASKHR_TRACE_FILE.
"""
from __future__ import annotations

import json
import sys
from collections import Counter


def load(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith("{") and '"askhr.trace"' in line:
                out.append(json.loads(line))
    return out


def pct(values: list[float], p: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(p * (len(v) - 1))))] if v else 0.0


def main(path: str) -> None:
    recs = load(path)
    lat = [r["latency_ms"] for r in recs]
    llm_turns = [r for r in recs if r["llm_calls"]]
    errors = Counter(e for r in recs for e in r["errors"])
    intents = Counter(r.get("intent") for r in recs)
    actions = Counter(f"{a['type']}:{a['status']}" for r in recs for a in r.get("actions", []))
    spans = Counter(s["name"] for r in recs for s in r["spans"])
    span_lat: dict[str, list[float]] = {}
    for r in recs:
        for s in r["spans"]:
            span_lat.setdefault(s["name"], []).append(s["duration_ms"])
    tin = sum(r["input_tokens"] for r in recs)
    tout = sum(r["output_tokens"] for r in recs)
    cost = sum(r["est_cost_usd"] for r in recs)
    print("# Tracing snapshot\n")
    print(f"- Turns: **{len(recs)}** ({len(llm_turns)} used the LLM)")
    print(f"- End-to-end latency: p50 {pct(lat, .5):.0f} ms, p95 {pct(lat, .95):.0f} ms, max {max(lat or [0]):.0f} ms")
    print(f"- Tokens: input {tin}, output {tout}; estimated cost US${cost:.4f} "
          f"(US${(cost / len(llm_turns) if llm_turns else 0):.5f} per LLM turn)")
    retried = sum(1 for r in recs for s in r["spans"] if int(s.get("attempts", 1) or 1) > 1)
    print(f"- Turns with errors: {sum(1 for r in recs if r['errors'])}; calls that needed a retry: {retried}\n")
    print("| Span | Calls | p50 ms | p95 ms |\n| --- | --- | --- | --- |")
    for name, n in spans.most_common():
        print(f"| {name} | {n} | {pct(span_lat[name], .5):.1f} | {pct(span_lat[name], .95):.1f} |")
    print("\n| Error | Count |\n| --- | --- |")
    for e, n in errors.most_common():
        print(f"| {e} | {n} |")
    print("\n| Intent | Turns |\n| --- | --- |")
    for i, n in intents.most_common():
        print(f"| {i} | {n} |")
    print("\n| Action | Count |\n| --- | --- |")
    for a, n in actions.most_common():
        print(f"| {a} | {n} |")
    print("\n## Sample traces\n")
    picks = []
    for want in ("policy_question", "leave_request", "hr_escalation"):
        r = next((x for x in recs if x.get("intent") == want and not x["errors"]), None)
        if r:
            picks.append(r)
    picks += [r for r in recs if r["errors"]][:2]
    for r in picks:
        print("```json\n" + json.dumps(r, indent=2) + "\n```\n")


if __name__ == "__main__":
    main(sys.argv[1])
