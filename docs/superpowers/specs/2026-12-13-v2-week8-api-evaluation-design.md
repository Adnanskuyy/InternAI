# V2 Week 8 Design — API & Answer-Quality Evaluation (Final Week)

**Date:** 2026-12-13
**Scope:** Pedoman §29 Week 8 — Tasks 8.1–8.6: FastAPI `POST /api/v1/ask` +
`/health` (§25), multi-turn through the API (§24), answer-quality eval harness
(§28), regression suite, Docker packaging, final report.
**Baseline (2026-12-13):** `uv run pytest -m "not slow" -q` → 381 passed,
12 deselected. Clean tree at `3aa2516`.

## 1. Problem

Weeks 1–7 shipped the full offline-verified stack: adapters → index →
retrieval (dense default, rerank opt-in) → context (state/resolver/rewriter) →
answer layer (§26 capability gate, §22 generator, §23 structured output,
citation validator, claim verifier). What remains per the Pedoman:

- No HTTP surface — the pipeline is only reachable via `scripts/ask_cli.py`.
- Answer quality is unmeasured — §28's citation correctness, claim support
  rate, and refusal correctness have no harness, no CSVs, no gates. The 3
  deferred golden rows (Q27 refusal, Q29/Q30 out-of-corpus) were never scored
  end-to-end.
- No deployment packaging.

v1 shipped this week once (`2026-08-20-islamic-rag-week8-api-eval-design.md`,
report `2026-08-20-week8-final-report.md`) but its baseline eval was deferred
pending an OpenAI key. v2 closes that gap: **model-of-record is the local
ollama container** (`ollama-islamic-rag`, OpenAI-compatible `/v1`, env
`OPENAI_BASE_URL=http://localhost:11434/v1`, `RAG_MODEL=qwen3.5:4b`, dummy
`OPENAI_API_KEY=***`), approved by the user 2026-12-13.

## 2. Goals

- Expose the full pipeline over HTTP per §25: `POST /api/v1/ask`
  (`conversation_id`, `question`, `options.sources`) + `GET /health`.
- Multi-turn through the API: same `conversation_id` across calls persists
  state; every turn re-retrieves (§24); follow-up resolution visible in the
  response.
- Answer-quality eval harness over `evaluation/questions.json` (41 rows):
  citation correctness, claim support rate, refusal correctness, recall@10
  (W6 definition), per-question + summary CSVs under
  `evaluation/results/v2/week8/`, committed gates, model-of-record stated.
- Harness supports subset runs (`--ids`, `--limit`, `--languages`) and
  `--skip-claim-verify` cheap mode: local inference is minutes per call, a
  full 41-row run is hours.
- Docker packaging (`Dockerfile`, `docker-compose.yml`: qdrant + api).
- Fast suite stays fully offline; live runs (eval, API smoke, slow tests)
  happen only in the orchestrator's wave against started containers.

## 3. Non-Goals

- Retrieval-level source filtering (see D2), retrieval changes of any kind —
  the W6 guardrail verdict (dense default) is untouched this week.
- LLM-as-judge rubric scoring; answer auto-rewriting on failed verification.
- Auth, CORS, rate limiting, API versioning beyond `/v1`.
- Fixing Arabic retrieval (carried finding, out of scope).

## 4. Decisions (v1 prior art → v2 revision)

| # | Decision | v1 | v2 rationale |
|---|---|---|---|
| D1 | Pydantic ONLY at the HTTP edge (`app/api/schemas.py`). Core `app/` stays plain dataclasses; conversion dataclass→schema happens in `app/api/`. | v1 used pydantic schemas at the edge too | FastAPI request validation is pydantic-native; hand-rolled validation would re-invent 422 semantics. The W7 dataclass convention applies to app logic, not the transport boundary. |
| D2 | `options.sources` (§25) is validated (unknown id → 422 naming it) and threaded into `ConversationPipeline` as per-turn `active_sources` metadata — NOT a retrieval filter. | v1 omitted the field entirely | Retrieval guardrail: any retrieval change needs a graded guardrail eval (W6 verdict). Source preference is recorded in state/TurnRecord; §26 already refuses/limits disabled kitab sources by name. Filtering deferred with documented reason. |
| D3 | `is_refusal(result) = not result.answer.sections`. | v1 checked `summary == ""` — WRONG for v2: v2 refusal results carry the refusal message in summary+conclusion with `sections=[]` (`_refusal_result` in `app/rag/pipeline.py`) | Deterministic; covers §26 refusal, empty-evidence insufficiency, and generator insufficiency shapes alike. |
| D4 | `/health` probes Qdrant only, never the LLM. | v1 same | The model-of-record is local ollama: an LLM health call takes minutes. Health must be fast and deterministic. |
| D5 | Model-of-record: local ollama `qwen3.5:4b`. | v1 assumed gpt-4o-mini ("negligible cost") and deferred the baseline | User-approved. Inference is minutes per call → the harness must support subset/cheap runs and survive hours-long full runs (per-question error capture, `--resume`). |
| D6 | Gates committed AFTER the baseline run; CLI ships PROPOSED values (citation ≥0.95, claim support ≥0.75, refusal ≥0.90, recall@10 ≥0.25), final values + rationale in the report. | v1 proposed the same numbers, never ran the baseline | First real baseline sets the gates; never invent numbers. |
| D7 | Error mapping: `AnswerGenerationError` and `LLMTransportError` → 502 JSON; request validation → 422; refusal → 200 (a refusal is a valid answer, not an error). | v1 mapped only `AnswerGenerationError` | Both are upstream LLM failures; the API never fabricates an answer on error. |
| D8 | Metrics return `MetricResult(name, score, ok, total)` instead of bare floats. | v1 returned floats | ok/total lands directly in CSVs and gates; per-language breakdown is CLI-side. |
| D9 | API response is the §23-shaped schema + turn metadata + evidence audit block (incl. `raw_locator`), not a raw `TurnResult` dump. | v1 returned `TurnResult` raw | §23 is the public contract; internal hits/scores stay internal; `raw_locator.file` is the project's auditability selling point. |
| D10 | compose ships `qdrant` + `api`; ollama stays the existing external container via `http://host.docker.internal:11434/v1`. | v1 compose had qdrant + api, external OpenAI | Model weights already live in the existing container volume; duplicating them in compose wastes GBs. |

## 5. Contracts (frozen — parallel workers build against these)

### 5.1 `app/evaluation/answer_metrics.py` (+ empty `app/evaluation/__init__.py`)

```python
@dataclass
class MetricResult:
    name: str
    score: float
    ok: int
    total: int

def is_refusal(result: AnswerResult) -> bool:
    """True when the answer carries no sections (refusal/insufficiency)."""

def citation_correctness(results: list[AnswerResult]) -> MetricResult:
    """ok = no citation_violations, over non-refusal results; total = non-refusals."""

def claim_support_rate(results: list[AnswerResult]) -> MetricResult:
    """ok = verification.status == "passed", over non-refusal results.
    "inconclusive" counts in total but not in ok."""

def refusal_correctness(results: list[AnswerResult], expected: list[bool]) -> MetricResult:
    """ok = is_refusal(result) == expected flag; total = len(results).
    Raise ValueError on length mismatch."""

def recall_at_10(turns: list[TurnResult], expected_ids: list[set[str]]) -> MetricResult:
    """W6 definition: expected set ⊆ {h.source_id for h in turn.hits[:10]},
    all-or-nothing, only over rows with non-empty expected."""
```

Imports: `AnswerResult` from `app.rag.pipeline` (re-exported), `TurnResult`
from `app.context.pipeline` (same as v1). Pure functions, no I/O.

### 5.2 `app/api/schemas.py` + `app/api/app.py` (+ conversion)

`app/api/schemas.py` (pydantic — the ONLY pydantic in v2 `app/`):

```python
class AskOptions(BaseModel):
    sources: list[str] | None = None

class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    options: AskOptions | None = None

class EvidenceOut(BaseModel):
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    raw_locator: dict = {}

class AnswerSectionOut(BaseModel):
    text: str
    evidence_ids: list[str]

class VerificationOut(BaseModel):
    status: str
    citation_violations: list[str]
    unsupported_claims: list[str]

class AnswerOut(BaseModel):
    summary: str
    sections: list[AnswerSectionOut]
    conclusion: str
    confidence: str
    limitations: list[str]
    verification: VerificationOut

class ClassificationOut(BaseModel):
    intent: str
    topic: str | None = None
    subtopic: str | None = None
    issue: str | None = None

class AskResponse(BaseModel):
    conversation_id: str
    turn_index: int
    resolution_kind: str
    detected_follow_up: bool
    standalone_question: str | None
    classification: ClassificationOut
    evidences: list[EvidenceOut]
    answer: AnswerOut | None
    elapsed_ms: float

class HealthResponse(BaseModel):
    status: str            # "ok" | "degraded"
    qdrant: bool
    collection: str
```

`app/api/convert.py` — `to_ask_response(turn: TurnResult) -> AskResponse`
(dataclass→schema, incl. `answer=None` when the answerer is inactive).

`app/api/app.py`:

```python
def create_app(pipeline: ConversationPipeline, capabilities: SourceCapabilities | None = None) -> FastAPI
```

- `POST /api/v1/ask` → validate `options.sources` against the registry ids
  (`capabilities` when provided, else skip validation); unknown id → 422
  detail `unknown source id: <id>`; run
  `pipeline.ask(conversation_id or "api-default", question, sources=...)`;
  `AnswerGenerationError` / `LLMTransportError` → 502 `{detail}`; return
  `to_ask_response(turn)`.
- `GET /health` → Qdrant probe through the pipeline's retriever (inspect the
  retriever for the client attribute; keep it fake-able in tests); unreachable
  → 503 `{"status": "degraded", "qdrant": false, "collection": ...}`.
- `capabilities=None` default keeps the factory usable without config in tests.

### 5.3 `ConversationPipeline.ask` gains `sources` (D2)

```python
def ask(self, conversation_id: str, question: str, *,
        lang: str | None = None, sources: list[str] | None = None) -> TurnResult:
```

When `sources is not None`: `state.active_sources = list(sources)` on every
turn (explicit request preference overrides classification), recorded in
`TurnRecord.sources`. `sources=None` default → zero behavior change (same
pattern as W7's `answerer=None`). No retrieval change. Existing tests in
`tests/test_context_pipeline.py` must stay green untouched.

### 5.4 `scripts/evaluate_answers.py`

Wiring cloned from `scripts/ask_cli.py` (`build_detector` /
`build_retriever` from `scripts.evaluate_retrieval`, `load_topics`,
`JsonConversationStore`). Answerer: `AnswerPipeline(OpenAICompatibleClient(
base_url=args.base_url, model=args.model), SourceCapabilities.from_config())`,
with an injectable `--skip-claim-verify` stub verifier returning
`("uncertain", [])` (recorded as `claim_verification=skipped` in the CSV).

- Fresh store per run: `tempfile.mkdtemp(prefix="eval-answers-")` (or
  `--store-dir`), conversation id per row `eval-{qid}`.
- Flags: `--ids "Q01,Q27"`, `--limit N` (first N in file order),
  `--languages "id,en"`, `--skip-claim-verify`, `--no-gate`, `--resume`,
  `--out-dir` (default `evaluation/results/v2/week8`), `--top-k`,
  `--collection`, `--mode` (dense default), `--base-url`, `--model`,
  `--questions` (default `evaluation/questions.json`).
- Per-question exceptions (transport etc.) are CAUGHT: row recorded with the
  error message, run continues; exit code reflects gates + error count.
- `--resume`: if the answers CSV exists in out-dir, skip ids already present
  without an error.
- Outputs (CSV):
  - `<slug>-answers.csv` — id, language, question, expected_refusal,
    actual_refusal, sections_count, citation_violation_count,
    verification_status, confidence, claim_verification, expected_count,
    top10_hit_count, recall_hit, elapsed_ms, error
  - `<slug>-summary.csv` — one row per metric (name, score, ok, total) +
    manifest row(s): model, collection, mode, top_k, subset flags, timestamp
- Gates: module constants (PROPOSED per D6) checked unless `--no-gate`;
  non-zero exit on breach; print each gate pass/fail with values.
- Row selection for the subset smoke run: Q01, Q03, Q27, Q29, Q30 (+ Q26 kitab).
- Slow-marker test coverage offline via injectable pipeline/answerer fakes
  (pattern: `tests/test_ask_cli.py`, `tests/test_evaluate_conversations_cli.py`).

### 5.5 `scripts/run_api.py`

Clone `ask_cli.py` wiring → `create_app(pipeline, SourceCapabilities.from_config())`
→ `uvicorn.run(app, host, port)`. Flags: `--host` (0.0.0.0), `--port` (8000),
`--top-k`, `--collection`, `--base-url`, `--model`. Injectable factory for
tests, same as `ask_cli.main(pipeline_factory=...)`.

### 5.6 Docker packaging

- `Dockerfile`: `python:3.13-slim`, `COPY --from=ghcr.io/astral-sh/uv`,
  `uv sync --frozen --no-dev`, copy `app/ scripts/ config/ pyproject.toml
  uv.lock`, `CMD ["uv", "run", "python", "scripts/run_api.py"]`.
- `docker-compose.yml`: `qdrant` (qdrant/qdrant, 6333, volume) + `api`
  (build `.`, 8000, `depends_on: [qdrant]`, env passthrough `OPENAI_API_KEY` /
  `OPENAI_BASE_URL` / `RAG_MODEL`; comment documents the local ollama default
  `OPENAI_BASE_URL=http://host.docker.internal:11434/v1`).

## 6. Waves & file ownership (swarm, 4 workers + orchestrator)

- **Wave 1 (parallel, 2 workers):**
  - W1 metrics: `app/evaluation/__init__.py`,
    `app/evaluation/answer_metrics.py`, `tests/test_answer_metrics.py`.
  - W2 API: `app/api/schemas.py`, `app/api/convert.py`, `app/api/app.py`,
    `app/context/pipeline.py` (sources param only), `tests/test_api.py`
    (+ sources-pipeline test may live in `tests/test_api.py`; do NOT touch
    `tests/test_context_pipeline.py`).
- **Wave 2 (parallel, 2 workers):**
  - W3 eval CLI (imports Wave-1 metrics): `scripts/evaluate_answers.py`,
    `tests/test_evaluate_answers_cli.py`.
  - W4 deployment (imports Wave-2 create_app): `scripts/run_api.py`,
    `tests/test_run_api.py`, `Dockerfile`, `docker-compose.yml`.
- **Wave 3 (orchestrator, no children):** live subset eval vs ollama+Qdrant →
  fix → full 41-row background run → commit gates from baseline → API smoke
  (uvicorn + curl) → `RUN_SLOW=1` suite against live Qdrant → README + master
  plan ticks → final report (Task 8.6).

## 7. Testing requirements

- Fast suite offline, green at 381+ new tests, zero network/Qdrant/LLM.
- `tests/test_answer_metrics.py`: refusal/clean citation, passed/failed/
  inconclusive verification, refusal correctness 2×2 (expected × actual),
  recall hit/miss/empty-expected exclusion, MetricResult ok/total, length
  mismatch raises. Use VERBATIM golden question strings where a question is
  needed (Q01, Q27).
- `tests/test_api.py`: happy path §23 shape, default conversation id,
  `options.sources` unknown id → 422, valid sources threaded into
  `TurnRecord.sources`, refusal passthrough → 200, `AnswerGenerationError`
  and `LLMTransportError` → 502, empty question → 422, `/health` ok +
  degraded 503, multi-turn: two POSTs same `conversation_id` → second turn
  `resolution_kind` is a follow-up kind and state file written (fake
  retriever + real `ConversationPipeline` + fake answerer, `tmp_path` store).
- `tests/test_evaluate_answers_cli.py` + `tests/test_run_api.py`: injectable
  fakes, offline, cover flag handling, CSV columns, gate pass/fail paths,
  error-row resilience, `--resume` skip.

## 8. Definition of done (Task 8.1–8.6)

- [ ] `uvicorn` serves `POST /api/v1/ask` end-to-end from live Qdrant +
      ollama; refusal question returns the §26 payload with 200; `/health`
      reflects Qdrant.
- [ ] Multi-turn through the API verified live (same conversation id, second
      turn resolves as follow-up, retrieval re-runs).
- [ ] `scripts/evaluate_answers.py` produced answers + summary CSVs for the
      full 41-row golden set with model-of-record `qwen3.5:4b` (local
      ollama), gates evaluated, thresholds committed with rationale.
- [ ] Fast suite green offline; slow suite run once against live Qdrant and
      recorded.
- [ ] Dockerfile + docker-compose.yml committed; `docker compose config`
      validates.
- [ ] Master plan Tasks 8.1–8.6 ticked; README status updated; final report
      with honest caveats + next-iteration roadmap.
