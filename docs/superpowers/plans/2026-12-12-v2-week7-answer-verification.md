# Week 7 Plan — Answer & Verification (swarm waves)

Spec: `docs/superpowers/specs/2026-12-12-v2-week7-answer-verification-design.md`
Baseline (2026-12-12): fast suite 284 passed, 12 deselected, offline.

## Task mapping (master plan Tasks 7.1–7.5)

| Master-plan task | Module(s) | Test file |
|---|---|---|
| 7.1 answer generator (§22) | `app/rag/answer.py` (+ `llm.py` transport) | `tests/test_answer.py`, `tests/test_llm_client.py` |
| 7.2 structured output (§23) | `app/rag/answer_models.py` | `tests/test_answer_models.py` |
| 7.3 claim verifier | `app/rag/verifier.py` | `tests/test_verifier.py` |
| 7.4 citation validator | `app/rag/citation.py` | `tests/test_citation.py` |
| 7.5 source-capability (§26) | `app/rag/capability.py` + `app/rag/pipeline.py` gates | `tests/test_capability.py`, `tests/test_answer_pipeline.py` |

Plus integration: `ConversationPipeline.answerer` + `TurnResult.answer`
(`app/context/pipeline.py`) and `scripts/ask_cli.py`.

## Build waves (parallel workers; strict TDD; orchestrator verifies and commits per task)

**Wave 1 — contracts + capability (2 workers, parallel):**
- W7-1: `app/rag/llm.py` + `app/rag/answer_models.py` + both test files
  (spec §5.1 — the frozen contracts every later module imports).
- W7-2: `app/rag/capability.py` + `tests/test_capability.py`
  (spec §5.2 — standalone, no contract dependency).
- Gate: orchestrator reviews diffs, runs the full fast suite, commits each
  task separately before Wave 2 starts.

**Wave 2 — generator + verifiers (3 workers, parallel, import Wave-1 contracts):**
- W7-3: `app/rag/answer.py` + `tests/test_answer.py` (spec §5.3).
- W7-4: `app/rag/citation.py` + `tests/test_citation.py` (spec §5.4).
- W7-5: `app/rag/verifier.py` + `tests/test_verifier.py` (spec §5.4).
- Gate: orchestrator verifies + commits each task.

**Wave 3 — composition (1 worker):**
- W7-6: `app/rag/pipeline.py` + `ConversationPipeline.answerer` /
  `TurnResult.answer` + `scripts/ask_cli.py` + `tests/test_answer_pipeline.py`
  + `tests/test_ask_cli.py` (spec §5.5–5.7). Runs against all landed modules.

**Close-out (orchestrator):**
- Full fast suite; per-task commits; tick master-plan Task 7.1–7.5 boxes;
  README status update; Week 7 report with honest caveats; live
  `ask_cli` spot-check only if `OPENAI_API_KEY` is available (Q27 + one
  normal question), outcome documented either way.

## Worker rules

- TDD Iron Law: one failing test → run it, watch it fail for the right
  reason → minimal implementation → green → next behavior. Vertical
  slices, never a test pile written upfront.
- Every worker ends with `uv run pytest -m "not slow" -q` green
  (baseline 284 passed, 12 deselected).
- NO git commands — the orchestrator owns history and commits per task.
- No `pyproject.toml` / `uv.lock` changes (openai already locked).
- No network, no Qdrant, no model downloads; all tests offline with fakes.
- `source_truth/` is read-only; only create/modify the files named in the
  worker's task.
- Windows git-bash: `cd "C:/Dev/03_Projects/InternAI"` first; native tools
  take forward-slash `C:/` paths (MSYS translation is off).
- Style: plain dataclasses like `app/rag/evidence.py`; test fakes follow
  `tests/conftest.py` / `tests/stubs.py` conventions.
