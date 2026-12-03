# Evidence

**NotebookLM demo (≤ 5 minutes):** https://notebook.google.com/notebook/5b52d947-e5d1-45a6-a0a8-0866c02352db/artifact/f11ea167-48e6-44eb-8ee7-8010b2ac79b8

| File | What it shows |
| --- | --- |
| [`tracing-snapshot.md`](tracing-snapshot.md) | Summary of every traced `/chat` turn from a local run: end-to-end and per-span latency, LLM token usage and estimated cost, errors (including an injected-fault run: HRIS 504s and LLM 529s), intents and actions, plus sample traces. |
| [`traces-sample.jsonl`](traces-sample.jsonl) | The raw trace lines behind the snapshot (one JSON object per turn, no personal data). |
| [`demo-script.md`](demo-script.md) | Main source for the NotebookLM demo (≤ 5 minutes). |
| [`readout.md`](readout.md) | Executive readout (HR Operations Director) and technical deep-dive outline (client architect). |

## How the snapshot was produced

```bash
tools/local_stack.sh start                                 # Ask HR + HRIS stub + offline LLM stub
python contract/smoke_test.py
python evals/run_evals.py --label "..."                    # 53 eval conversations
# fault run: restart the stubs with HRIS_STUB_FAIL_504_RATE=0.6 and FAKE_LLM_FAIL_RATE=0.7, send a few turns
python tools/trace_report.py var/traces.jsonl > evidence/tracing-snapshot.md
```

The LLM in this run is the offline stub (`tools/fake_llm`), so token counts are estimates from prompt size (≈ 4 characters per token) — the prompt sizes are real, the model is not. Re-run the same commands with a real `LLM_BASE_URL`/`LLM_API_KEY` to replace the snapshot with production-model numbers.
