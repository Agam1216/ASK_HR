#!/usr/bin/env bash
# Run Ask HR + HRIS stub + offline LLM stub as plain processes (no Docker).
# Usage: tools/local_stack.sh start|stop     Logs and traces go to ./var/.
# For a real model, export LLM_BASE_URL / LLM_API_KEY / LLM_MODEL before "start".
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p var
case "${1:-start}" in
  start)
    export HRIS_API_KEY="${HRIS_API_KEY:-local-dev-key}"
    HRIS_STUB_FAIL_504_RATE="${HRIS_STUB_FAIL_504_RATE:-0}" nohup uvicorn hris_stub.app:app --port 8080 --no-access-log > var/hris-stub.log 2>&1 &
    FAKE_LLM_FAIL_RATE="${FAKE_LLM_FAIL_RATE:-0}" nohup uvicorn tools.fake_llm.app:app --port 8090 --no-access-log > var/fake-llm.log 2>&1 &
    sleep 2
    HRIS_BASE_URL="${HRIS_BASE_URL:-http://127.0.0.1:8080}" \
    LLM_PROVIDER="${LLM_PROVIDER:-anthropic}" LLM_MODEL="${LLM_MODEL:-claude-sonnet-5-5}" \
    LLM_BASE_URL="${LLM_BASE_URL:-http://127.0.0.1:8090}" LLM_API_KEY="${LLM_API_KEY:-offline-stub}" \
    LLM_CIN_BASE_URL="${LLM_CIN_BASE_URL:-}" LLM_CIN_API_KEY="${LLM_CIN_API_KEY:-}" \
    EMBEDDING_MODEL="${EMBEDDING_MODEL:-text-embedding-3-small}" EMBEDDING_BASE_URL="${EMBEDDING_BASE_URL:-}" \
    EMBEDDING_API_KEY="${EMBEDDING_API_KEY:-}" ASKHR_TRACE_FILE="${ASKHR_TRACE_FILE:-var/traces.jsonl}" \
      nohup uvicorn askhr.api:app --port 8000 --workers 1 --no-access-log > var/askhr.log 2>&1 &
    sleep 3 && curl -fsS http://127.0.0.1:8000/ready && echo
    ;;
  stop)
    pkill -f "uvicorn askhr.api:app" || true
    pkill -f "uvicorn hris_stub.app:app" || true
    pkill -f "uvicorn tools.fake_llm.app:app" || true
    ;;
esac
