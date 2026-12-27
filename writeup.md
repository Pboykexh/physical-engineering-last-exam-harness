# Plan-Verify: A Stdlib-Only Harness for Physical-Engineering's Last Exam
*Kaggle Writeup draft (≤2,000 words) — fill bracketed results after official dev run.*

## Problem
PLE's 85 long-horizon tasks (structural, civil, electrical, mechanical) grade
exact deliverable files. Failures are usually harness failures: unread inputs,
wrong paths/formats, unit errors, unverified totals, or running out of time
without a deliverable. The model is sponsored and fixed; the harness is the lever.

## Architecture
[Figure 1: architecture diagram — evaluator ⇄ WebSocket ⇄ serve.py → harness
loop → sponsored model; tools exec/read/write/http into task container.]
`serve.py` implements protocol v1 in pure Python stdlib (handshake, masked/
fragmented frames, ping/pong), so the bundle has zero dependencies and starts
in well under the 120s limit. `harness.py` runs a plan-verify loop on
Gemini 3.8 Flash via the injected OpenAI-compatible endpoint, with tool
calling, usage reporting, 429/5xx backoff, a context guard, and a hard
time-budget wrap-up 5 minutes before the task deadline.

## Method
The system prompt enforces an engineering workflow: (1) inventory and read
all inputs first; (2) written plan — deliverables with exact paths, governing
codes named in the task, checks to run; (3) small verified steps, units on
every quantity, dimensional and order-of-magnitude checks, assumptions stated
never invented data; (4) a complete initial deliverable written early, then
refined; (5) a mandatory verification pass — the harness refuses the model's
first "done", forcing re-reading deliverables and running checks — before a
final summary listing paths, key results, assumptions and checks actually run.

## Results
[Figure 2: score vs cost on 29 dev tasks. Figure 3: failure breakdown.]
Local validation so far: unit tests for tool dispatch/verify-nudge/offline
fallback (2/2) and a mock evaluator speaking the real protocol over 3
synthetic tasks (beam, voltage drop, pipe flow), 3/3 clean `done` handshakes.
Official dev-set score: **[PENDING — run kit check + eval/run.py]**.
No score is claimed until that run exists.

## Failure analysis & limitations
Expected failure modes: MCP-heavy tasks (hundreds of tools), CAD/binary
deliverables the text loop handles poorly, very long inputs vs context guard,
and model arithmetic slips that verification may not catch. Mitigations
planned: MCP tool filtering, spreadsheet/CAD helper scripts in-container,
and a second-model-check pass if cost allows.

## Reproducibility
Stdlib-only Python 3.12; `submission.yaml` declares model and serve command;
no secrets in repo. [GitHub link + commit hash to add at submission.]
