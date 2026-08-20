# Week 8 Report — FastAPI API & Answer-Quality Evaluation (Final)

**Date:** 2026-08-20
**Scope:** Pedoman §29 week 8 (final): FastAPI service (§25), answer-quality evaluation (§28), deployment packaging.

## What shipped

- `app/api/schemas.py` — `AskRequest` (`question` required, optional `conversation_id`)
- `app/api/app.py` — `create_app(pipeline)` exposing `POST /api/v1/ask` (→ `TurnResult`, 502 on `AnswerGenerationError`) and `GET /health` (Qdrant probe, 503 when unreachable)
- `scripts/run_api.py` — uvicorn launcher wiring the full hybrid pipeline + answerer from env (`OPENAI_API_KEY` / `OPENAI_BASE_URL` / `RAG_MODEL`, `QDRANT_URL` override)
- `Dockerfile` — python:3.13-slim + uv, non-dev sync; `docker-compose.yml` — `qdrant` + `api` services (API depends on Qdrant, mounts conversation data, forwards the LLM env)
- `app/evaluation/answer_metrics.py` — `citation_correctness`, `claim_support_rate`, `refusal_correctness`, `recall_at_10`, `is_refusal`
- `scripts/evaluate_answers.py` — end-to-end eval CLI over `questions.json` + `conversations.json`, per-question/answer rows and summary CSV, gate enforcement (`check_gates`), conversation-store reset per item for reproducible runs
- Golden extension — `expected_refusal` schema + refusal goldens Q26–Q30 in `evaluation/questions.json` (Q01–Q30 total; Q26–Q28 disabled-source refusals, Q29–Q30 out-of-corpus no-refusal)
- New dependencies: `fastapi`, `uvicorn`, `httpx`

## Test results

- Fast suite: **228 passed, 2 deselected (slow), 0 failed** — fully offline, no network, no API key.
- API tests (`tests/test_api.py`) exercise `POST /api/v1/ask` and `GET /health` against an injected fake pipeline: happy path, default `conversation_id`, LLM error → 502, empty question → 422, health ok / degraded → 503.

## Evaluation results

**Deferred — no numbers reported (see below).** The live answer-quality baseline run (Task 4) was not executed: it requires an OpenAI API key that is not available in this environment. The evaluation harness is implemented and gated but has not been run against the model, so no metric values are reported here. Nothing in this report is fabricated.

## Committed gates

Proposed in `scripts/evaluate_answers.py` and enforced unless `--no-gate`:

| gate | threshold | rationale |
|---|---|---|
| `citation_correctness` | 0.95 | citation validation is deterministic; violations only on malformed evidence, so near-1.0 is expected |
| `claim_support_rate` | 0.75 | claim verification is LLM-based; week-6 findings cap realistic support below 1.0 (weak retrieval evidence, F2/F3) |
| `refusal_correctness` | 0.90 | exact-match of actual vs expected refusal over all entries; deterministic comparator |
| `recall_at_10` | 0.25 | floor anchored to the week-4/5 dense baseline (~0.25); graded-set recall runs higher (0.702 in week 6) |

These are proposed values pending the deferred baseline run; no Task 4 adjustment was made because the baseline has not run.

## Deferred baseline eval (Task 4)

- The live answer-quality run (all four metrics above) is **deferred pending an OpenAI API key**, which is not available in this environment.
- The four metrics and the committed gates are implemented in `scripts/evaluate_answers.py` and unit-tested, but **not yet measured** against the model.
- The API smoke test (docker compose up + curl) is likewise deferred pending the key (the answerer needs `OPENAI_API_KEY`).
- **No metric values are reported for the baseline.** Per the project rule, every metric must trace to committed CSVs/golden sets; with no run there are no CSVs and no numbers.

## Deviations

- **§5.1 empty-hits-refusal assumption:** the design assumed the empty-hits refusal path would be exercised via out-of-corpus goldens with `expected_refusal: true`. On a populated index empty hits are effectively unreachable (every query returns candidates), so the out-of-corpus goldens (Q29–Q30) were authored **`expected_refusal: false`** — they assert the pipeline answers from available evidence rather than refusing. Refusal-correctness coverage comes from the disabled-source gate (Q26–Q28, naming Fathul Qarib / Fathul Mu'in), which is reachable via the §26 source-capability gate.

## 8-week wrap-up

| week | scope | status |
|---|---|---|
| 1–2 | indexing (E5 multilingual embeddings, sources, exact detection) | shipped |
| 3 | retrieval evaluation (binary golden set, first-hit rank) | shipped |
| 4 | hybrid retrieval (BM25 + RRF) | shipped |
| 5 | context (classifier, rewriter, resolver, state) | shipped |
| 6 | reranker evaluation | shipped — out-of-the-box rerank is a net negative |
| 7 | answer + verification (structured answer, claim verifier, citation validator) | shipped |
| 8 | FastAPI API + answer-quality eval + packaging | shipped (baseline eval deferred pending API key) |

Open findings (F2 near-dup crowding, F3 Arabic, F5 hybrid underperformance) remain open and are carried into the V2 roadmap in `docs/superpowers/reports/2026-08-19-week6-findings-and-next-iteration.md`. Recommended V2 sequence there: **P0.1 fine-tune the cross-encoder on the graded set → P0.2 language-aware scoring → P1.1 hybrid fusion tuning → P0.2b per-language search fields** (with P2.1 eval CI first so every change is measured), then P2.2/P2.3 cheap wins. Guardrail: keep dense as the default retriever until a rerank/fusion configuration beats it on graded nDCG@10.

## No LLM-generated numbers

Every metric in this project traces to the committed CSVs (`evaluation/results/*.csv`) and the committed golden sets (`evaluation/questions.json`, `evaluation/conversations.json`). The week-8 baseline was not run, so no baseline numbers are reported — none are invented. The only test figure reported here (228 passed) is the verified fast-suite output from this branch.