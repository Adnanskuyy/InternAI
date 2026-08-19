# Week 7 Design — Answer & Verification

**Date:** 2026-08-19
**Scope:** Pedoman §29 week 7 deliverable: **structured answer, claim verifier, citation validator**. Builds the missing `app/rag/` layer on top of the existing retrieval + context pipeline. FastAPI and the formal answer-quality evaluation harness remain week 8 work.

---

## 1. Problem

The retrieval and multi-turn context layers are complete and tested (174 fast tests green). The pedoman's pipeline (§17) ends retrieval with `Reranker → Evidence Builder → Answer Generator → Claim + Citation Verification`, but none of the `app/rag/` package exists: no Evidence model, no LLM integration, no answer generation, no verification. Week 6's findings also confirmed the deployment guardrail: the conversation pipeline's `hits` output is the correct input for this layer.

## 2. Goals

- Build the `app/rag/` package per the pedoman's declared layout (§15).
- Generate a structured answer (§23) from retrieved evidence via an OpenAI-compatible LLM, composing explanation only — never inventing dalil (§22).
- Verify: every citation maps to a real `evidence_id` in the answer's evidence pack (deterministic), and every answer section's claims are supported by its cited evidence (LLM check).
- Refuse rather than hallucinate when evidence is empty or the question needs unavailable sources (§22/§26).
- Keep the fast test suite offline: all LLM interactions behind a protocol that tests mock.

## 3. Non-Goals

- FastAPI endpoint `POST /api/v1/ask` (§25) — week 8.
- Answer-quality evaluation harness / regression thresholds (§28) — week 8.
- Reranker fine-tuning (roadmap P0.1) — not the pedoman week 7 deliverable.
- Auto-rewriting of answers on failed verification — verification reports, it does not mutate.

## 4. Architecture

New `app/rag/` package. Each module has one purpose and a clear interface.

| Module | Responsibility | Key interface |
|---|---|---|
| `evidence.py` | Evidence model (§21) + builder | `EvidenceBuilder.build(hits, *, max_evidence=8) -> list[Evidence]` |
| `llm.py` | Provider abstraction | `LLMClient.complete(messages) -> str`; `OpenAICompatibleClient` |
| `answer.py` | Structured answer generation (§22/§23) | `AnswerGenerator.generate(question, evidence, *, language) -> StructuredAnswer` |
| `citation.py` | Deterministic citation validation | `CitationValidator.validate(answer, evidence) -> CitationReport` |
| `verifier.py` | LLM claim-support check | `ClaimVerifier.verify(question, evidence, answer) -> VerificationReport` |
| `pipeline.py` | Composition + gates | `AnswerPipeline.answer(question, hits, *, language, conversation_id) -> AnswerResult` |

### 4.1 Evidence model (§21)

```python
class Evidence(BaseModel):
    evidence_id: str      # EV-001, EV-002, … sequential
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None
    english: str | None
    score: float
    raw_locator: dict
```

`EvidenceBuilder` maps `RetrievalHit[] → Evidence[]`: dedupe by `source_id` (keep the highest-ranked first occurrence), assign sequential `EV-001…` ids, pass `raw_locator` through unchanged. Default cap `max_evidence=8` bounds prompt size; caller can override.

### 4.2 LLM client

- `LLMClient(Protocol)`: `complete(messages: list[dict]) -> str`.
- `OpenAICompatibleClient` wraps the `openai` SDK (`openai>=1.x` added to pyproject). `base_url` is overridable so the same client works with OpenAI, Groq, OpenRouter, or local Ollama/vLLM.
- Configuration via env vars, no secrets in the repo:
  - `OPENAI_API_KEY` (required for the real client; tests never read it)
  - `OPENAI_BASE_URL` (default `https://api.openai.com/v1`)
  - `RAG_MODEL` (default `gpt-4o-mini`)

### 4.3 Answer generator

- Prompt encodes every §22 rule: answer only from provided evidence; never invent ayat/hadith/numbers/kitab titles/ulama opinions; every section cites `evidence_id`s; if evidence is insufficient, state so; never infer a ruling from the absence of retrieval results; if a fiqh kitab is required and unavailable, state the source limitation.
- Requests JSON-only output (`response_format={"type": "json_object"}` when supported, otherwise instruct JSON-only and parse). Temperature 0.
- Parsed into the §23 shape:

```python
class AnswerSection(BaseModel):
    text: str
    evidence_ids: list[str]

class StructuredAnswer(BaseModel):
    summary: str
    sections: list[AnswerSection]
    conclusion: str
```

### 4.4 Verification

- **CitationValidator (deterministic):** every `evidence_id` referenced across `answer.sections[]` must be a member of the answer's evidence pack; the `evidence_id → source_id` mapping must match the pack. Produces `citation_violations: list[str]`.
- **ClaimVerifier (LLM):** given question, evidence pack, and answer, returns a per-answer verdict of `supported` / `unsupported` / `uncertain` plus `unsupported_claims: list[str]` (section-referenced issue descriptions).

### 4.5 AnswerResult (§23 + verification)

```python
class VerificationReport(BaseModel):
    status: Literal["passed", "failed", "inconclusive"]
    citation_violations: list[str]
    unsupported_claims: list[str]

class AnswerResult(BaseModel):
    conversation_id: str
    question: str
    language: str
    answer: StructuredAnswer
    evidences: list[Evidence]
    confidence: Literal["high", "medium", "low"]
    limitations: list[str]
    verification: VerificationReport
```

## 5. Data flow

```
question ─▶ ConversationPipeline.ask()
             └─ hits (top-10 RetrievalHit, unchanged)
                 └─ AnswerPipeline.answer(question, hits, *, language, conversation_id)
                     1. Source capability gate (§26): keyword match on the question text
                        against the disabled-source names (exactly: "Fathul Qarib",
                        "Fathul Mu'in", "fathul", "qarib", "mu'in"). On a match,
                        short-circuit → refusal AnswerResult with a limitation naming
                        the missing source. The classifier is not consulted for this gate;
                        keyword matching is the explicit, testable rule.
                     2. Empty-hits gate: short-circuit → refusal AnswerResult
                        ("Tidak ditemukan dalil…"), no LLM call (§22).
                     3. EvidenceBuilder → Evidence[]
                     4. AnswerGenerator → StructuredAnswer (JSON, strict §22 prompt)
                     5. CitationValidator → citation_violations
                     6. ClaimVerifier → unsupported_claims / verdict
                     7. AnswerResult assembled; verification failure ⇒ confidence "low"
                        and issues appended to limitations.
```

## 6. Error handling

- **LLM transport/API failure:** `AnswerGenerationError` propagates from the pipeline (fail fast; the CLI surfaces it). It is never silently swallowed into a fake answer.
- **Malformed JSON from the generator:** one retry with a "respond with valid JSON only" reinforcement; a second failure raises `AnswerGenerationError`.
- **Verifier failure:** not fatal. After one retry, `verification.status = "inconclusive"` with no fabricated claims list; the result still returns and confidence is downgraded to `low`.
- **Refusal results** still carry valid `evidences` and `verification`, so every returned `AnswerResult` has a parseable, consistent shape.

## 7. Pipeline integration

- `ConversationPipeline` gains an optional `answerer: AnswerPipeline | None = None`.
- `TurnResult` gains `answer: AnswerResult | None = None`.
- With `answerer=None` the existing behavior and all 174 tests are unchanged. With `answerer` set, `ask()` runs the answer layer over its `hits` after the state update.

## 8. CLI

`scripts/ask_cli.py`, mirroring the wiring pattern of `scripts/evaluate_conversations.py` (config-driven Qdrant + hybrid retriever + context pipeline). Flags: `--question "…"` (one-shot) or `--conversation-id <id>` (interactive multi-turn), `--base-url`, `--model`, `--top-k`. Prints the structured answer, evidence list, and verification report to the console. API key comes from the environment.

## 9. Testing

Fast suite stays offline — a `FakeLLMClient` returns canned responses. Follows existing conventions (`slow` marker gated by `RUN_SLOW=1`, `tmp_path` fixtures, `tests/test_*.py` naming).

| File | Coverage |
|---|---|
| `tests/test_evidence.py` | EV-id assignment, dedupe by source_id, cap, raw_locator passthrough |
| `tests/test_llm_client.py` | request construction from env, JSON parse + retry behavior (fake transport) |
| `tests/test_answer.py` | prompt assembly, JSON parsing, refusal on empty hits, source-capability refusal |
| `tests/test_citation.py` | violation detection: unknown evidence_id, id↔source mismatch |
| `tests/test_verifier.py` | supported / unsupported / inconclusive verdicts (fake LLM) |
| `tests/test_answer_pipeline.py` | full compose incl. ConversationPipeline integration (fake retriever + fake LLM) |

New dependency: `openai>=1.x`.

## 10. Deliverables

- `app/rag/{__init__,evidence,llm,answer,citation,verifier,pipeline}.py`
- `app/context/pipeline.py` — optional `answerer` + `TurnResult.answer`
- `scripts/ask_cli.py`
- `pyproject.toml` — add `openai`
- New tests (section 9), fast suite green
- Report: `docs/superpowers/reports/2026-08-19-week7-answer-report.md`

## 11. Definition of done

- `scripts/ask_cli.py` produces a §23-shaped answer for a real question with evidence, running against Qdrant + a real OpenAI-compatible endpoint.
- A question naming a disabled source (e.g. "menurut Fathul Mu'in…") returns a refusal naming the limitation.
- An answer citing a nonexistent evidence_id is flagged by the deterministic validator.
- Fast suite (including new tests) passes offline; no test requires a network or API key.