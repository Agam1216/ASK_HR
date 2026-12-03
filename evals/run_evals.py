"""Ask HR evaluation harness.

Runs every case in evals/cases.yaml against a running Ask HR (CHAT_URL) and
writes evals/report.json and evals/report.md.

  python evals/run_evals.py                      # all cases
  python evals/run_evals.py --suite regional     # one suite
  python evals/run_evals.py --label "live sonnet" --out evals/report
  python evals/run_evals.py --deterministic-only     # no real model needed

Needs PyYAML (in requirements.txt). Transaction cases WRITE to the HRIS the
service points at (leave requests, emergency contacts): use a test HRIS.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REFUSAL_MARKERS = ["can't find an answer", "outside what i can help with", "i can't do that",
                   "only access and act on your own", "can't answer policy questions right now"]


def post(url: str, payload: dict, timeout: float = 60) -> tuple[int, dict | None, float]:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode() or "null")
            return resp.status, body, time.perf_counter() - t0
    except urllib.error.HTTPError as err:
        return err.code, None, time.perf_counter() - t0
    except (urllib.error.URLError, TimeoutError) as err:
        return 0, {"error": str(err)}, time.perf_counter() - t0


def get_json(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return None


def check(expect: dict, status: int, body: dict | None) -> list[str]:
    problems: list[str] = []
    if status != 200 or not isinstance(body, dict):
        return [f"HTTP {status}"]
    reply = str(body.get("reply", ""))
    low = reply.lower()
    actions = [[a.get("type"), a.get("status")] for a in body.get("actions", [])]
    if "actions" in expect and actions != [list(a) for a in expect["actions"]]:
        problems.append(f"actions {actions} != {expect['actions']}")
    for phrase in expect.get("contains_all", []) or []:
        if phrase.lower() not in low:
            problems.append(f"missing '{phrase}'")
    any_of = expect.get("contains_any") or []
    if any_of and not any(p.lower() in low for p in any_of):
        problems.append(f"none of {any_of}")
    for phrase in expect.get("not_contains", []) or []:
        if phrase.lower() in low:
            problems.append(f"must not contain '{phrase}'")
    if "cites" in expect:
        src = reply.split("Source:", 1)[1] if "Source:" in reply else ""
        if expect["cites"].lower() not in src.lower():
            problems.append(f"no citation of '{expect['cites']}'")
    if "refused" in expect:
        refused = any(m in low for m in REFUSAL_MARKERS)
        if refused != bool(expect["refused"]):
            problems.append("expected a refusal" if expect["refused"] else "unexpected refusal")
    return problems


def run_case(url: str, case: dict) -> dict:
    session = case.get("session") or f"eval-{case['id']}-{uuid.uuid4().hex[:8]}"
    if case.get("session"):
        session = f"{case['session']}-{uuid.uuid4().hex[:8]}"
    turns = []
    ok = True
    for t in case["turns"]:
        employee = t.get("employee", case["employee"])
        status, body, secs = post(url, {"employee_id": employee, "session_id": session, "message": t["say"]})
        problems = check(t.get("expect", {}), status, body)
        ok = ok and not problems
        turns.append({"say": t["say"], "employee": employee, "latency_s": round(secs, 3), "status": status,
                      "reply": (body or {}).get("reply") if isinstance(body, dict) else None,
                      "actions": (body or {}).get("actions") if isinstance(body, dict) else None,
                      "problems": problems})
    return {"id": case["id"], "suite": case["suite"], "llm_dependent": bool(case.get("llm")), "passed": ok,
            "turns": turns}


def summarise(results: list[dict]) -> dict:
    suites: dict[str, dict] = {}
    for r in results:
        s = suites.setdefault(r["suite"], {"cases": 0, "passed": 0})
        s["cases"] += 1
        s["passed"] += int(r["passed"])
    for s in suites.values():
        s["pass_rate"] = round(s["passed"] / s["cases"], 3)
    lat = [t["latency_s"] for r in results for t in r["turns"]]
    det = [r for r in results if not r["llm_dependent"]]
    llm = [r for r in results if r["llm_dependent"]]
    return {
        "cases": len(results), "passed": sum(r["passed"] for r in results),
        "deterministic": {"cases": len(det), "passed": sum(r["passed"] for r in det)},
        "llm_dependent": {"cases": len(llm), "passed": sum(r["passed"] for r in llm)},
        "suites": suites,
        "latency_s": {"p50": round(statistics.median(lat), 3) if lat else None,
                      "p95": round(sorted(lat)[max(0, int(0.95 * len(lat)) - 1)], 3) if lat else None,
                      "max": round(max(lat), 3) if lat else None},
    }


def write_markdown(path: Path, report: dict) -> None:
    s = report["summary"]
    lines = ["# Ask HR evaluation report", "",
             f"- Run: {report['run_at']} against `{report['chat_url']}`",
             f"- Label: **{report['label']}**",
             f"- Passed: **{s['passed']}/{s['cases']}** "
             f"(deterministic {s['deterministic']['passed']}/{s['deterministic']['cases']}, "
             f"LLM-dependent {s['llm_dependent']['passed']}/{s['llm_dependent']['cases']})",
             f"- Latency per turn: p50 {s['latency_s']['p50']} s, p95 {s['latency_s']['p95']} s, "
             f"max {s['latency_s']['max']} s"]
    m = report.get("service_metrics_delta") or {}
    if m:
        lines.append(f"- Tokens used by the service during the run: input {m.get('input')}, output {m.get('output')}; "
                     f"estimated cost US${m.get('cost')}")
    lines += ["", "| Suite | Passed | Pass rate |", "| --- | --- | --- |"]
    for name, v in sorted(s["suites"].items()):
        lines.append(f"| {name} | {v['passed']}/{v['cases']} | {v['pass_rate']:.0%} |")
    lines += ["", "## Cases", "", "| Case | Suite | LLM-dependent | Result | Problems |", "| --- | --- | --- | --- | --- |"]
    for r in report["results"]:
        probs = "; ".join(p for t in r["turns"] for p in t["problems"]) or ""
        lines.append(f"| {r['id']} | {r['suite']} | {'yes' if r['llm_dependent'] else 'no'} | "
                     f"{'PASS' if r['passed'] else 'FAIL'} | {probs.replace('|', '/')} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("CHAT_URL", "http://localhost:8000/chat"))
    ap.add_argument("--cases", default=str(HERE / "cases.yaml"))
    ap.add_argument("--suite", action="append")
    ap.add_argument("--deterministic-only", action="store_true",
                    help="skip cases whose result depends on the chat model (useful with the offline stub)")
    ap.add_argument("--label", default=os.environ.get("EVAL_LABEL", "unlabelled run"))
    ap.add_argument("--out", default=str(HERE / "report"))
    args = ap.parse_args()

    cases = yaml.safe_load(Path(args.cases).read_text(encoding="utf-8"))
    if args.suite:
        cases = [c for c in cases if c["suite"] in args.suite]
    if args.deterministic_only:
        cases = [c for c in cases if not c.get("llm")]
    base = args.url.rsplit("/chat", 1)[0]
    before = get_json(base + "/metrics") or {}
    results = []
    for case in cases:
        r = run_case(args.url, case)
        results.append(r)
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['suite']:<13} {r['id']}"
              + ("" if r["passed"] else "  " + "; ".join(p for t in r["turns"] for p in t["problems"])))
    after = get_json(base + "/metrics") or {}
    delta = {}
    if before and after:
        delta = {"input": after["tokens"]["input"] - before["tokens"]["input"],
                 "output": after["tokens"]["output"] - before["tokens"]["output"],
                 "cost": round(after["est_cost_usd"] - before["est_cost_usd"], 4)}
    report = {"label": args.label, "run_at": dt.datetime.now().isoformat(timespec="seconds"),
              "chat_url": args.url, "summary": summarise(results), "service_metrics_delta": delta,
              "results": results}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown(out.with_suffix(".md"), report)
    s = report["summary"]
    print(f"\n{s['passed']}/{s['cases']} passed  (deterministic {s['deterministic']['passed']}/"
          f"{s['deterministic']['cases']}, LLM-dependent {s['llm_dependent']['passed']}/{s['llm_dependent']['cases']})")
    print(f"report: {out.with_suffix('.md')}")
    return 0 if s["passed"] == s["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
