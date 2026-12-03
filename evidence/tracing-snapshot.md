# Tracing snapshot

> Local run on 2026-12-03: Ask HR + HRIS stub + **offline LLM stub** (`tools/fake_llm`), 53 eval conversations, the smoke tests, then a fault run with HRIS 504s (60 %) and LLM 529s (70 %, 300 ms delay). Latencies therefore exclude real model time (expect +2–6 s per LLM call with Sonnet); token counts are estimated from real prompt sizes. See `evidence/README.md` to regenerate with the production model.

- Turns: **74** (38 used the LLM)
- End-to-end latency: p50 5 ms, p95 2217 ms, max 3421 ms
- Tokens: input 46712, output 3230; estimated cost US$0.1886 (US$0.00496 per LLM turn)
- Turns with errors: 6; calls that needed a retry: 17

| Span | Calls | p50 ms | p95 ms |
| --- | --- | --- | --- |
| hris.get_profile | 64 | 2.2 | 405.3 |
| llm.router | 38 | 1.8 | 1105.6 |
| llm.answer | 35 | 2.3 | 1107.1 |
| hris.get_leave_balance | 9 | 1.9 | 1207.7 |
| hris.create_leave_request | 1 | 2.2 | 2.2 |
| hris.update_emergency_contact | 1 | 2.1 | 2.1 |

| Error | Count |
| --- | --- |
| llm.router:server_error | 5 |
| llm.answer:server_error | 3 |
| hris.get_leave_balance:upstream_timeout | 1 |

| Intent | Turns |
| --- | --- |
| policy_question | 35 |
| leave_request | 8 |
| hr_escalation | 7 |
| emergency_contact_update | 6 |
| leave_balance | 5 |
| injection_blocked | 3 |
| out_of_scope | 3 |
| other_employee_blocked | 2 |
| greeting | 1 |
| capabilities | 1 |
| nothing_pending | 1 |
| leave_request_cancelled | 1 |
| emergency_contact_update_cancelled | 1 |

| Action | Count |
| --- | --- |
| hr_escalation:completed | 7 |
| leave_request:pending_confirmation | 4 |
| emergency_contact_update:pending_confirmation | 2 |
| leave_request:completed | 1 |
| leave_request:cancelled | 1 |
| emergency_contact_update:completed | 1 |
| emergency_contact_update:cancelled | 1 |

## Sample traces

```json
{
  "type": "askhr.trace",
  "trace_id": "3fc6d2e1869c48ab",
  "ts": "2026-12-03T12:18:37+0530",
  "employee_ref": "47701e754cf0",
  "session_ref": "3208a0930937",
  "latency_ms": 145.8,
  "llm_calls": 2,
  "input_tokens": 1382,
  "output_tokens": 108,
  "est_cost_usd": 0.005766,
  "errors": [],
  "route_source": "llm",
  "intent": "policy_question",
  "actions": [],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 124.3,
      "method": "GET",
      "status": 200,
      "attempts": 1
    },
    {
      "name": "llm.router",
      "duration_ms": 16.4,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "input_tokens": 451,
      "output_tokens": 31,
      "attempts": 1
    },
    {
      "name": "llm.answer",
      "duration_ms": 2.5,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "input_tokens": 931,
      "output_tokens": 77,
      "attempts": 1
    }
  ]
}
```

```json
{
  "type": "askhr.trace",
  "trace_id": "06197363f15c4763",
  "ts": "2026-12-03T12:18:38+0530",
  "employee_ref": "47701e754cf0",
  "session_ref": "9eb1f2d11463",
  "latency_ms": 5.7,
  "llm_calls": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "est_cost_usd": 0.0,
  "errors": [],
  "route_source": "rules",
  "intent": "leave_request",
  "actions": [
    {
      "type": "leave_request",
      "status": "pending_confirmation"
    }
  ],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 2.6,
      "method": "GET",
      "status": 200,
      "attempts": 1
    },
    {
      "name": "hris.get_leave_balance",
      "duration_ms": 1.7,
      "method": "GET",
      "status": 200,
      "attempts": 1
    }
  ]
}
```

```json
{
  "type": "askhr.trace",
  "trace_id": "2dddb8b55b61406c",
  "ts": "2026-12-03T12:18:38+0530",
  "employee_ref": "cdc056d2db07",
  "session_ref": "b99876bf7d46",
  "latency_ms": 2.9,
  "llm_calls": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "est_cost_usd": 0.0,
  "errors": [],
  "intent": "hr_escalation",
  "actions": [
    {
      "type": "hr_escalation",
      "status": "completed"
    }
  ],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 1.9,
      "method": "GET",
      "status": 200,
      "attempts": 1
    }
  ]
}
```

```json
{
  "type": "askhr.trace",
  "trace_id": "79443c4c86694a5b",
  "ts": "2026-12-03T12:18:42+0530",
  "employee_ref": "89b5104e5c32",
  "session_ref": "f406eaedd990",
  "latency_ms": 1624.5,
  "llm_calls": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "est_cost_usd": 0.0,
  "errors": [
    "hris.get_leave_balance:upstream_timeout"
  ],
  "route_source": "rules",
  "intent": "leave_balance",
  "actions": [],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 417.5,
      "method": "GET",
      "status": 200,
      "attempts": 2
    },
    {
      "name": "hris.get_leave_balance",
      "duration_ms": 1206.6,
      "method": "GET",
      "attempts": 3,
      "error": "upstream_timeout"
    }
  ]
}
```

```json
{
  "type": "askhr.trace",
  "trace_id": "a9863311b5bb4844",
  "ts": "2026-12-03T12:18:44+0530",
  "employee_ref": "e773eda14077",
  "session_ref": "b4a750f8d35a",
  "latency_ms": 2218.9,
  "llm_calls": 2,
  "input_tokens": 852,
  "output_tokens": 73,
  "est_cost_usd": 0.003651,
  "errors": [
    "llm.router:server_error"
  ],
  "route_source": "fallback",
  "intent": "policy_question",
  "actions": [],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 2.3,
      "method": "GET",
      "status": 200,
      "attempts": 1
    },
    {
      "name": "llm.router",
      "duration_ms": 1107.0,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "attempts": 2,
      "error": "server_error"
    },
    {
      "name": "llm.answer",
      "duration_ms": 1108.2,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "input_tokens": 852,
      "output_tokens": 73,
      "attempts": 2
    }
  ]
}
```

