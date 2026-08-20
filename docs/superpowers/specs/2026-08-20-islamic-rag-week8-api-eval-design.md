# Week 8 Design — API & Answer-Quality Evaluation

**Date:** 2026-08-20
**Scope:** Pedoman §29 week 8 (final) deliverables: FastAPI endpoint `POST /api/v1/ask` (§25) and the answer-quality evaluation harness with regression thresholds (§28). Closes the 8-week roadmap; V2 roadmap items (reranker fine-tuning, Arabic fixes, hybrid fusion tuning) remain deferred.

---

## 1. Problem

Weeks 1–7 shipped retrieval (dense/sparse/hybrid/rerank), multi-turn context (state/resolver/rewriter/classifier), and the `app/rag/` answer layer (Evidence, LLM client, structured answer, citation validator, claim verifier, pipeline with refusal gates). What remains per the pedoman:

- No HTTP surface — the system is only reachable via `scripts/ask_cli.py`.
- No answer-quality evaluation — §28's answer-side metrics (citation correctness at answer-body level, claim support, refusal correctness) are unmeasured; regression thresholds do not exist.
- No deployment packaging — no Dockerfile or compose service for the API.

The pedoman PDF was unavailable to the planning model; requirements are reconstructed from the §25/§28 references recorded in the week 1–7 specs/reports (noted in §5).

## 2. Goals

- Expose the full pipeline (context + retrieval + answer + verification) over HTTP with `POST /api/v1/ask` (§25) and a `GET /health` endpoint.
- Build a reproducible answer-quality evaluation harness (§28): run both golden sets end-to-end, compute four metrics (citation correctness, claim support rate, refusal correctness, recall@10 after context resolution), and enforce regression thresholds that fail the run on breach.
- Extend the golden set with refusal cases so refusal behavior is measurable, not just unit-tested.
- Keep the fast test suite fully offline: the API is tested with an injected fake pipeline; the eval metrics are tested against hand-built `AnswerResult` fixtures.
- Close the 8-week roadmap with a final report that links the V2 roadmap.

## 3. Non-Goals

- V2 roadmap items: reranker fine-tuning (P0.1), Arabic-capable retrieval (P0.2), hybrid fusion tuning (P1.1), eval CI (P2.1).
- LLM-as-judge rubric scoring (faithfulness/relevance/completeness 1–5) — judging reuses the week-7 verifiers.
- Auth, rate limiting, CORS, API versioning beyond `/v1`.
- Answer auto-rewriting on failed verification (verification reports and downgrades confidence only, unchanged from week 7).

## 4. API design (§25)

### 4.1 Layout

- `app/api/__init__.py` — empty package marker
- `app/api/schemas.py` — request/response Pydantic models
- `app/api/app.py` — `create_app(pipeline) -> FastAPI` factory; injected pipeline, no global state
- `scripts/run_api.py` — entrypoint: build Qdrant client + hybrid retriever + context pipeline + `AnswerPipeline` (wiring cloned from `scripts/ask_cli.py`), then `uvicorn.run(create_app(pipeline), host="0.0.0.0", port=8000)`

### 4.2 Endpoints

| Endpoint | Behavior |
|---|---|
| `POST /api/v1/ask` | Body `{question: str, conversation_id: str | None = None}` (default conversation id `"api-default"`). Runs `ConversationPipeline.ask()`; returns the full `TurnResult` (resolution_kind, detected_follow_up, standalone_question, classification, evidence_ids, hits, elapsed_ms) incl. the §23 `AnswerResult` (summary, sections with evidence_ids, conclusion, evidences, confidence, limitations, verification). Refusals return **200** with the refusal payload. |
| `GET /health` | `{status: "ok"\|"degraded", qdrant: bool, collection: str}`; **503** with `status: "degraded"` when Qdrant is unreachable. |

### 4.3 Error semantics

- `AnswerGenerationError` (LLM transport/JSON failure) → **502** with a JSON error body. Never a fabricated answer.
- Request validation errors → FastAPI default **422**.
- Verifier failures are non-fatal by design (week-7 behavior): `verification.status = "inconclusive"`, confidence `low`, still 200.

### 4.4 Deployment

- `Dockerfile` at repo root: `python:3.13-slim` + uv, `uv sync --frozen`, `uv run uvicorn` via `scripts/run_api.py` entry.
- `docker-compose.yml`: new `api` service, port `8000:8000`, `depends_on: [qdrant]`, env pass-through `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `RAG_MODEL` (defaults per week-7 `app/rag/llm.py`).

### 4.5 Testing (`tests/test_api.py`)

`TestClient` with a fake pipeline (same pattern as week 7's fake retriever/LLM) + `tmp_path` store:

- ask happy path → 200, `AnswerResult` shape, turn metadata present
- refusal result passthrough → 200 with refusal payload
- `AnswerGenerationError` → 502
- validation error (empty question) → 422
- `/health` ok + degraded (fake client raising)
- conversation persistence across two calls with the same `conversation_id` (state file written)

Fully offline; new test deps `httpx` (required by TestClient) and runtime deps `fastapi`, `uvicorn`.

## 5. Evaluation harness (§28)

### 5.1 Golden extension

`evaluation/questions.json` schema gains `expected_refusal: bool = false`. Author ~5 new entries:

| Entry | Content | Expected |
|---|---|---|
| 2 × disabled-source | Explicitly name "Fathul Qarib" / "Fathul Mu'in" (§26 gate) | `expected_refusal: true`, `expected: []` |
| 3 × out-of-corpus scope | Topics with no dalil in the index (e.g. contemporary/fiqh questions outside corpus) | `expected_refusal: true`, `expected: []` |

Author from registry/corpus knowledge; IDs verified against the index before commit. No new schema for `conversations.json` (refusal coverage via unit tests there).

### 5.2 Metrics (`app/evaluation/answer_metrics.py`)

Pure functions over `AnswerResult`/`TurnResult` fixtures — no network, no LLM:

| Metric | Computation | Kind |
|---|---|---|
| Citation Correctness | `CitationValidator`-style zero-violation check (reuse `app.rag.citation`), over non-refusal answers | deterministic |
| Claim Support Rate | `verification.status == "passed"`, over non-refusal answers; `inconclusive` counted separately, not as passed | week-7 verifier |
| Refusal Correctness | actual refusal (empty hits refusal or source-capability refusal) == `expected_refusal`, over all entries | deterministic |
| Recall@10 after resolution | week-5 definition: `expected` IDs ⊆ top-10 hit IDs, over retrieval turns (excludes evidence-reference turns) | deterministic |

`app/evaluation/__init__.py` empty marker. Naming/units follow `app/retrieval/metrics.py`.

### 5.3 CLI (`scripts/evaluate_answers.py`)

Wiring cloned from `ask_cli.py`. Runs:

- questions set: each entry in a fresh conversation (`conversation_id = f"eval-q-{id}"`)
- conversations set: turn-by-turn through `ConversationPipeline.ask()`

Flags: `--conversation-id` (debug single), `--base-url`, `--model`, `--top-k`, `--skip-claim-verify` (deterministic-only cheap mode), `--no-gate`. Outputs:

- `evaluation/results/<date>-answer-eval-answers.csv` — one row per question/turn: id, language, expected/actual refusal, citation violations, verification status, confidence, recall hit, elapsed_ms
- `evaluation/results/<date>-answer-eval-summary.csv` — aggregate rows per metric + per-language where applicable

Marked `slow` (gated by `RUN_SLOW=1`, existing pattern). Cost: ~60 answer + ~60 verifier calls on gpt-4o-mini — negligible.

### 5.4 Regression thresholds

Gate in the CLI: non-zero exit on breach unless `--no-gate`. First live run establishes the baseline; committed gates proposed:

| Metric | Proposed gate | Basis |
|---|---|---|
| Citation Correctness | ≥ 0.95 | deterministic; week-7 validator is exact |
| Claim Support Rate | ≥ 0.75 | verifier-dependent; adjusted to baseline in same week |
| Refusal Correctness | ≥ 0.90 | deterministic gate + authored goldens |
| Recall@10 after resolution | ≥ 0.25 | week-4/5 baseline floor — must not degrade |

Final thresholds committed to the CLI after the baseline run, with values and rationale in the report.

### 5.5 Testing (`tests/test_answer_metrics.py`)

Hand-built `AnswerResult`/`TurnResult` fixtures covering: citation violation vs clean, passed/failed/inconclusive verification, refusal expected/actual (true/true, true/false, false/true, false/false), recall hit/miss, evidence-reference turn exclusion, aggregate + per-language summaries. Offline.

## 6. Task order

1. Golden extension — `expected_refusal` schema + ~5 entries (validated)
2. `app/evaluation/` metrics module + tests
3. `scripts/evaluate_answers.py` + slow test
4. Baseline eval run → commit thresholds in gate
5. `app/api/` (schemas, app factory) + tests
6. `scripts/run_api.py` + Dockerfile + compose `api` service; curl smoke test
7. Week 8 / final report

## 7. Deliverables

- `app/api/{__init__,schemas,app}.py`, `scripts/run_api.py`
- `app/evaluation/{__init__,answer_metrics}.py`, `scripts/evaluate_answers.py`
- `Dockerfile`, `docker-compose.yml` `api` service
- `evaluation/questions.json` — `expected_refusal` + ~5 new entries
- `pyproject.toml` — add `fastapi`, `uvicorn`, `httpx`
- New tests: `tests/test_api.py`, `tests/test_answer_metrics.py`
- Report: `docs/superpowers/reports/2026-08-20-week8-final-report.md`

## 8. Definition of done

- `docker compose up` → `POST /api/v1/ask` returns a §23 verified answer from live Qdrant + real LLM; a disabled-source question returns a refusal payload; `/health` reflects Qdrant reachability.
- `scripts/evaluate_answers.py` produces all four metrics over both golden sets; gates pass with committed thresholds.
- Fast suite green offline (no test requires network or API key).
- Week 8 / final report committed, linking the V2 roadmap.
