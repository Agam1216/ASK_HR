# Tracing snapshot

- Turns: **73** (36 used the LLM)
- End-to-end latency: p50 5 ms, p95 1206 ms, max 3427 ms
- Tokens: input 47784, output 3221; estimated cost US$0.1917 (US$0.00532 per LLM turn)
- Turns with errors: 2

| Span | Calls | p50 ms | p95 ms |
| --- | --- | --- | --- |
| hris.get_profile | 63 | 1.5 | 406.2 |
| llm.router | 36 | 1.4 | 302.8 |
| llm.answer | 33 | 1.6 | 1106.5 |
| hris.get_leave_balance | 9 | 1.6 | 404.6 |
| hris.create_leave_request | 1 | 1.6 | 1.6 |
| hris.update_emergency_contact | 1 | 1.6 | 1.6 |

| Error | Count |
| --- | --- |
| hris_profile:upstream_timeout | 1 |
| hris.get_profile:upstream_timeout | 1 |
| llm_router:server_error | 1 |
| llm.router:server_error | 1 |
| llm.answer:server_error | 1 |

| Intent | Turns |
| --- | --- |
| policy_question | 33 |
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
| hris_unavailable | 1 |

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
  "trace_id": "3fcf3653f1304486",
  "ts": "2026-12-03T12:14:05+0530",
  "employee_ref": "47701e754cf0",
  "session_ref": "ee6ae90ab8f3",
  "latency_ms": 83.1,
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
      "duration_ms": 65.9,
      "method": "GET",
      "status": 200,
      "attempts": 1
    },
    {
      "name": "llm.router",
      "duration_ms": 13.5,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "input_tokens": 451,
      "output_tokens": 31,
      "attempts": 1
    },
    {
      "name": "llm.answer",
      "duration_ms": 2.3,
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
  "trace_id": "4b502de9aecc42ba",
  "ts": "2026-12-03T12:14:05+0530",
  "employee_ref": "47701e754cf0",
  "session_ref": "0bc59a3db643",
  "latency_ms": 4.7,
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
      "duration_ms": 1.4,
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
  "trace_id": "b99521903a414bff",
  "ts": "2026-12-03T12:14:05+0530",
  "employee_ref": "cdc056d2db07",
  "session_ref": "42af1d104153",
  "latency_ms": 1.7,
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
      "duration_ms": 1.4,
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
  "trace_id": "ea250b7ba30b45b6",
  "ts": "2026-12-03T12:14:17+0530",
  "employee_ref": "e773eda14077",
  "session_ref": "d419f78a9aa9",
  "latency_ms": 1205.7,
  "llm_calls": 0,
  "input_tokens": 0,
  "output_tokens": 0,
  "est_cost_usd": 0.0,
  "errors": [
    "hris_profile:upstream_timeout",
    "hris.get_profile:upstream_timeout"
  ],
  "intent": "hris_unavailable",
  "actions": [],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 1205.5,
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
  "trace_id": "a1f4f68065704d3f",
  "ts": "2026-12-03T12:14:20+0530",
  "employee_ref": "146106476a41",
  "session_ref": "a79457b29a66",
  "latency_ms": 3427.1,
  "llm_calls": 2,
  "input_tokens": 0,
  "output_tokens": 0,
  "est_cost_usd": 0.0,
  "errors": [
    "llm_router:server_error",
    "llm.router:server_error",
    "llm.answer:server_error"
  ],
  "route_source": "fallback",
  "intent": "policy_question",
  "actions": [],
  "spans": [
    {
      "name": "hris.get_profile",
      "duration_ms": 1209.1,
      "method": "GET",
      "status": 200,
      "attempts": 3
    },
    {
      "name": "llm.router",
      "duration_ms": 1105.6,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "attempts": 2,
      "error": "server_error"
    },
    {
      "name": "llm.answer",
      "duration_ms": 1111.4,
      "model": "claude-sonnet-5-5",
      "endpoint": "global",
      "provider": "anthropic",
      "attempts": 2,
      "error": "server_error"
    }
  ]
}
```

