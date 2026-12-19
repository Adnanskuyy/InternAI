# Week 7 Report — Answer & Verification

**Date:** 2026-12-12
**Scope:** Pedoman §29 Week 7 — Tasks 7.1–7.5: §22 answer rules, §23
structured output, §22.5 claim verifier, citation validator, §26 source
capability. Spec:
`docs/superpowers/specs/2026-12-12-v2-week7-answer-verification-design.md`.
FastAPI (§25) and the answer-quality eval harness (§28) stay Week 8.

## 1. What shipped

All modules are plain dataclasses (v2 convention — no pydantic in `app/`).

- `app/rag/llm.py` — `LLMClient` protocol + `OpenAICompatibleClient`
  (env: `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `RAG_MODEL`; temperature 0;
  JSON `response_format` passthrough; transport wrapped in
  `LLMTransportError`; injectable SDK stub for offline tests).
- `app/rag/answer_models.py` — §23 shapes (`AnswerSection`,
  `StructuredAnswer`, `VerificationReport`, `AnswerResult`) +
  `parse_structured_answer` (empty sections list is VALID —
  insufficiency answers carry no citations).
- `app/rag/capability.py` — `SourceCapabilities` reading
  `config/sources.json` enabled flags, with **refined §26 semantics**:
  refuse only when the question names kitab sources and NONE named is
  enabled; mixed availability answers from what exists + limitation
  naming the rest. v1 refused on any disabled-name mention — corrected
  against golden-set Q28 (names Qarib AND Mu'in, expects a Qarib answer).
- `app/rag/answer.py` — `AnswerGenerator`: §22 rules verbatim in the
  prompt, numbered evidence blocks (`EV-001 — <source> (<reference>)`),
  JSON-only + exactly one retry → `AnswerGenerationError`; transport
  errors propagate.
- `app/rag/citation.py` — deterministic `CitationValidator`: unknown
  `evidence_id` and uncited-section violations, message names the
  offender.
- `app/rag/verifier.py` — `ClaimVerifier`: §22.5 prompt rule (never
  infer from retrieval absence), verdicts supported / unsupported /
  uncertain; transport or repeated malformed → `("inconclusive", [])`;
  `verify()` never raises.
- `app/rag/pipeline.py` — `AnswerPipeline`: capability gate →
  empty-evidence gate → generate → citation-validate → claim-verify →
  assemble, with the deterministic status/confidence ladder from spec
  §5.5.
- `app/context/pipeline.py` — `ConversationPipeline` gains optional
  `answerer`; `TurnResult` gains `answer`. `answerer=None` default:
  zero behavior change (all existing pipeline tests green).
- `scripts/ask_cli.py` — one-shot + interactive CLI mirroring the
  `evaluate_conversations.py` wiring; injectable factories for tests.

## 2. Test results

`uv run pytest -m "not slow" -q` → **381 passed, 12 deselected**
(week-start baseline: 284). +97 new tests across 9 new files, all
offline — no network, Qdrant, model downloads, or API keys in any
test. `tests/test_context_pipeline.py` re-run green immediately after
the `ConversationPipeline` change.

## 3. Behavior verification — live spot-check (2026-12-12)

Against live Qdrant (docker container `qdrant-islamic-rag`, collection
`islamic-sources-v3-kitab`, status green, 14,403 points / 42,319
vectors):

- **Q27 "Apa hukum wudhu menurut Fathul Mu'in?" → refusal, VERIFIED
  LIVE.** Retrieval returned 10 evidences (Fiqih Empat Mazhab, Fathul
  Qorib, Sahih al-Bukhari); the §26 capability gate short-circuited
  **before any LLM call**; output: "Sumber yang dimaksud belum
  tersedia di basis data saat ini: Fathul Mu'in. Jawaban tidak dapat
  diberikan tanpa dalil dari sumber tersebut." — no answer sections,
  confidence low, verification passed, limitation naming the source.
  Matches the golden-set expectation (`expected_refusal: true`).
- **Full-path generation attempt → blocked by endpoint quota.** The
  only locally available OpenAI-compatible endpoint returned HTTP 429
  `token_quota_exceeded`: monthly limit 350,000,000 tokens, used
  355,866,103, remaining 0 (quota month 2026-12). The CLI behaved per
  spec §6 — surfaced the transport error, exited 1, no fabricated
  answer. **Documented skip:** rerun when the endpoint quota resets or
  point `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `RAG_MODEL` at any
  funded OpenAI-compatible endpoint. The §22 generation + verification
  path itself is covered by 24 offline pipeline/CLI tests with fakes.

## 4. TDD honesty notes

- Nearly all new behaviors earned a genuine red before green
  (per-worker red→green logs: ModuleNotFoundError / wrong-exception /
  wrong-assert failures observed first, then minimal fixes).
- `tests/test_ask_cli.py` (10 tests) landed after the CLI
  implementation in the composition worker's build order —
  characterization of glue code, not test-first. Noted honestly, not
  redone.
- A handful of guard/pin tests (empty-sections-valid, transport
  propagation, prompt-content pins, duplicate-valid-citation) passed
  on first run as designed regression guards over earlier slices;
  workers reported each as such rather than manufacturing reds.

## 5. Guardrail & carry-over findings

- **Retrieval untouched** — the W6 verdict (dense default, rerank
  opt-in) stands; no retrieval code modified this week.
- **Arabic remains near-zero** (W6 finding, unchanged, out of scope).
- **Claim verification is LLM-based** and degrades to `inconclusive`;
  the deterministic citation validator is the hard gate. Confidence
  is a deterministic mapping from verification outcome — never LLM
  self-grading.
- **Answer quality is not yet measured:** citation-correctness,
  claim-support rate, and refusal correctness over the golden set are
  Week 8's eval harness (Task 8.3). This week shipped the machinery
  those metrics will score.
- v1 behaviors revised this week (spec Decisions table): capability
  refusal semantics (Q28-correct), dataclasses instead of pydantic,
  and `AnswerPipeline` consuming W6 `Evidence` objects instead of
  rebuilding evidence from raw hits.

## 6. Next week — W8 API & evaluation

FastAPI `POST /api/v1/ask` + `/health` (§25), multi-turn through the
API, the answer-quality eval harness (citation correctness, claim
support rate, refusal correctness incl. the 3 deferred golden rows
Q27/Q29/Q30), regression suite, Docker packaging, final report —
master plan Tasks 8.1–8.6.

## 7. Artifacts

- Spec `433e0ec` · plan `afb8135` · contracts `fc694e9` · capability
  `1afdfde` · generator `1340c9f` · citation `ac97c3b` · verifier
  `095bccf` · pipeline+integration `8058cdf` · CLI `cf17165`
- Live spot-check output: §3 of this report
- Build method: 3-wave swarm, 6 workers on
  `opencode-go/deepseek-v4.1-flash` (standing user pin), waves gated by
  orchestrator suite re-runs (332 → 357 → 381), commits made only after
  each wave verified green

## 8. Method note

`uv run pytest -m "not slow" -q` → 381 passed, 12 deselected. Live
Qdrant started via `docker start qdrant-islamic-rag`. The ask CLI is
env-driven: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `RAG_MODEL`
(default base `https://api.openai.com/v1`).
