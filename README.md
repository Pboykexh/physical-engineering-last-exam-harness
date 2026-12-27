# Precious Plan-Verify — PLE Agent Harness

Open-source agent harness for Kaggle **Physical-Engineering's Last Exam**
($400,000; deadline 5 Jan 2027 23:59 UTC = 6 Jan 00:59 WAT).
85 engineering tasks (29 public dev, 56 hidden), 6h/task, WebSocket protocol.

## Design
- `serve.py` — stdlib-only WebSocket server (protocol v1: task/exec/read_file/
  write_file/http/result/log/usage/done, ping/pong, fragmented frames).
  No pip dependencies → install step omitted, tiny bundle, fast startup.
- `harness.py` — plan-verify loop on a Google-sponsored model
  (`google-cloud/gemini-3.8-flash`, OpenAI-compatible endpoint injected by
  evaluator): inventory inputs → plan deliverables/codes/checks → small
  verified steps with units → write deliverable early → mandatory verify
  nudge (re-read, run checks) before final summary. Retries 429/5xx with
  backoff, reports usage, context guard, time-budget wrap-up.
- Offline fallback (no model key): inventories workdir and says so honestly —
  used for local smoke tests, never in scored runs.

## Run locally
```bash
python3 tests/test_harness.py     # unit tests (mocked model)
python3 eval/mock_eval.py         # mock evaluator, 3 synthetic tasks
PORT=8765 python3 serve.py        # serve one task
```
Official check (needs Docker + competition kit, not run here):
`python -m kit check .` then `eval/run.py .` for dev-set `artifacts/`.

## Status / honesty
Local mock evaluation only (`artifacts/local_eval_results.json`): protocol,
tool dispatch and done-handshake verified 3/3 synthetic tasks. **No official
dev-set score yet** — that requires the kit/Docker and a sponsored-model key,
and `artifacts/` here is local logs, not official dev artifacts. Do not
submit until kit check + dev run pass and repo is pushed to GitHub.
