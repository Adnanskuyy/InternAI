# Week 7 Report — Answer & Verification

**Date:** 2026-08-19
**Scope:** Pedoman §29 week 7: structured answer, claim verifier, citation validator.

## What shipped

- `app/rag/evidence.py` — `Evidence` (§21) + `EvidenceBuilder` (EV-001…, dedupe, cap 8, raw_locator passthrough)
- `app/rag/llm.py` — `LLMClient` protocol + `OpenAICompatibleClient` (env config: OPENAI_API_KEY / OPENAI_BASE_URL / RAG_MODEL)
- `app/rag/answer.py` — `AnswerGenerator` + `OpenAICompatibleGenerator` (§22 prompt, JSON retry)
- `app/rag/citation.py` — deterministic `CitationValidator` (unknown evidence_id / source_id-as-evidence)
- `app/rag/verifier.py` — LLM `ClaimVerifier` (supported/unsupported/uncertain; inconclusive on failure)
- `app/rag/pipeline.py` — `AnswerPipeline` with source-capability gate (§26) + empty-hits refusal (§22)
- `app/context/pipeline.py` — optional `answerer`; `TurnResult.answer`
- `scripts/ask_cli.py` — config-driven CLI with interactive/one-shot modes
- New dependency: `openai>=1.0`

## Test results

- Fast suite: 206 passed, 2 skipped, 0 failed (6 new test files added; suite runs offline with fake LLM clients).
- No network, no API key required by any test.

## Verification behavior

- Citation violations → `verification.status = "failed"`, confidence `low`, limitation appended.
- Unsupported claims → `verification.status = "failed"`, confidence `low`, limitation appended.
- Verifier LLM failure → `inconclusive`, confidence `low`.
- Refusal (disabled source / empty hits) → no LLM call; confidence `low`; limitation text explains why.

## Retrospective

- The refusal gates mean the LLM is never asked to answer without evidence — consistent with §22.
- Verification reports and downgrades confidence; it does not rewrite answers (deferred).
- FastAPI (§25) and the answer-quality eval harness (§28) remain week 8 work.