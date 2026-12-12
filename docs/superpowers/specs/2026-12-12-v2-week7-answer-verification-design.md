# Week 7 Design — Answer & Verification (v2)

**Date:** 2026-12-12
**Scope:** Pedoman §29 Week 7 — Tasks 7.1–7.5: answer generator under
strict §22 rules, §23 structured output, claim verifier (§22.5),
deterministic citation validator, source-capability handling (§26).
FastAPI (§25) and the formal answer-quality eval harness (§28 / plan
Task 8.3) stay Week 8.

## 1. Problem

Weeks 1–6 of the v2 rebuild are complete (fast-suite baseline at design
time: 284 passed, 12 deselected, fully offline). The pipeline ends at
`TurnResult.evidences`: `build_evidences()` wraps every hit into an
`Evidence` carrying `EV-001…` and a `raw_locator` back to the raw source
file. Nothing composes an answer, verifies one, or refuses when the
sources cannot support one.

v1 built this layer once (spec `2026-08-19-islamic-rag-week7-answer-design.md`,
report `2026-08-19-week7-answer-report.md`, 206 tests green). Its module
layout, refusal gates, and error handling are proven and reused here.
Two v1 behaviors are revised for v2 (Decisions table).

## 2. Goals

- Generate §23 structured answers where every sentence composes from the
  evidence pack — the LLM explains, never originates dalil (§22).
- Verify every answer twice: deterministic citation validation (every
  cited `evidence_id` exists in the pack; every section cites ≥1), then
  an LLM claim-support check that never infers from retrieval absence
  (§22.5).
- Refuse rather than hallucinate: disabled-source questions and
  no-evidence questions never reach the generator LLM.
- Keep the fast suite offline: every LLM interaction sits behind the
  `LLMClient` protocol; tests use fakes.

## 3. Non-Goals

- FastAPI multi-turn API (§25) — Week 8 (Tasks 8.1–8.2).
- Answer-quality eval harness / thresholds (§28) — Week 8 (Task 8.3).
- Auto-rewriting answers that fail verification — verification reports
  and downgrades confidence; it does not mutate.
- Retrieval changes — the W6 guardrail verdict (dense default) stands.
- Any new dependency — `openai>=1.0,<4` is already in
  `pyproject.toml` / `uv.lock`.

## 4. Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Module placement | `app/rag/{llm,answer_models,capability,answer,citation,verifier,pipeline}.py` | Pedoman §15 layout; v1-proven |
| Model style | Plain dataclasses + explicit parse/validate functions | v2 convention (`Evidence`, `TurnResult` are dataclasses); v1 used pydantic — v2 does not |
| Evidence input | `AnswerPipeline.answer()` consumes W6 `Evidence` objects, not raw hits | v1 rebuilt evidence from hits; v2 already has `build_evidences()` upstream in `ConversationPipeline` |
| Capability semantics | Refuse only when the question names kitab sources and NONE named is enabled; if some are enabled → answer from what is available + limitation naming the rest | v1 refused on any disabled-name keyword; the golden set disproves that: Q28 names Fathul Qarib AND Fathul Mu'in and expects an answer from Qarib pages |
| Capability truth | `config/sources.json` `enabled` flags (fathul_muin is present, `enabled: false`) | §26 requires knowing active capabilities; the config already encodes them |
| LLM config | Env-driven: `OPENAI_API_KEY`, `OPENAI_BASE_URL` (default `https://api.openai.com/v1`), `RAG_MODEL`; temperature 0; JSON-only output | No secret/endpoint committed; the same client works with any OpenAI-compatible endpoint |
| Verification order | Citations validated deterministically first, claims verified second | Cheap hard gate before the expensive soft gate |
| Verifier failure | `inconclusive` + confidence `low`, never fatal | v1 rule; an unreachable verifier must not block the answer |
| Confidence mapping | Deterministic from verification outcome (no LLM self-grading) | Explicit and testable |
| Build method | Swarm TDD per `docs/superpowers/plans/2026-12-12-v2-week7-answer-verification.md`; every task ends with the fast suite green; the orchestrator verifies and commits per task | Repo workflow (spec → plan → TDD build → report) with parallel workers |

## 5. Architecture

New modules in `app/rag/` (current state: evidence, query_analyzer,
terminology, translation). One purpose per module:

| Module | Task | Responsibility | Key interface |
|---|---|---|---|
| `llm.py` | 7.1 base | OpenAI-compatible transport behind a protocol | `OpenAICompatibleClient.complete(messages, *, temperature, response_format) -> str` |
| `answer_models.py` | 7.2 | §23 shapes + parse/validate | `parse_structured_answer(payload) -> StructuredAnswer` |
| `capability.py` | 7.5 | Source-capability gate (§26) | `SourceCapabilities.decide(question) -> CapabilityDecision` |
| `answer.py` | 7.1+7.2 | Strict §22 generation | `AnswerGenerator.generate(question, evidences, *, language) -> StructuredAnswer` |
| `citation.py` | 7.4 | Deterministic citation validation | `CitationValidator.validate(answer, evidences) -> list[str]` |
| `verifier.py` | 7.3 | LLM claim-support check | `ClaimVerifier.verify(question, evidences, answer) -> tuple[str, list[str]]` |
| `pipeline.py` | 7.5+compose | Gates + assembly | `AnswerPipeline.answer(question, evidences, *, language, conversation_id) -> AnswerResult` |

### 5.1 Contracts (built first — all other modules import these)

```python
# app/rag/llm.py
class LLMClient(Protocol):
    def complete(self, messages: list[dict], *, temperature: float = 0.0,
                 response_format: dict | None = None) -> str: ...

class LLMTransportError(RuntimeError): ...

class OpenAICompatibleClient:  # implements LLMClient
    def __init__(self, *, client=None, api_key: str | None = None,
                 base_url: str | None = None, model: str | None = None) -> None: ...
    # api_key/base_url/model default from OPENAI_API_KEY / OPENAI_BASE_URL
    # (fallback https://api.openai.com/v1) / RAG_MODEL env; missing api_key
    # or model raises LLMTransportError with a clear message at call time.
    # `client` allows tests to inject a stub SDK object; production builds
    # openai.OpenAI(base_url=..., api_key=...). Transport/API errors are
    # wrapped in LLMTransportError; response_format and temperature pass
    # through to the SDK call.
```

```python
# app/rag/answer_models.py
@dataclass
class AnswerSection:
    text: str
    evidence_ids: list[str]

@dataclass
class StructuredAnswer:
    summary: str
    sections: list[AnswerSection]
    conclusion: str

@dataclass
class VerificationReport:
    status: str                    # "passed" | "failed" | "inconclusive"
    citation_violations: list[str]
    unsupported_claims: list[str]

@dataclass
class AnswerResult:
    conversation_id: str
    question: str
    language: str
    answer: StructuredAnswer
    evidences: list[Evidence]       # reuse app.rag.evidence.Evidence
    confidence: str                 # "high" | "medium" | "low"
    limitations: list[str]
    verification: VerificationReport

class AnswerValidationError(ValueError): ...

def parse_structured_answer(payload: dict) -> StructuredAnswer:
    # validates shape: summary/sections/conclusion present and str/typed;
    # each section has non-empty text and a list of evidence_ids
    # (an empty sections list is VALID — insufficiency answers carry
    # no citations).
```

### 5.2 Capability gate (Task 7.5)

```python
# app/rag/capability.py
@dataclass
class CapabilityDecision:
    refusal: bool
    missing_sources: list[str]   # display names of named-but-unavailable sources
    reason: str | None          # set when refusal is True

class SourceCapabilities:
    # Static alias table (explicit and testable; case- and
    # apostrophe-insensitive substring matching):
    #   "fathul_qarib":       ["fathul qarib", "fathul qorib", "qarib", "qorib"]
    #   "fathul_muin":        ["fathul mu'in", "fathul muin", "mu'in", "muin"]
    #   "fiqih_empat_mazhab": ["fiqih empat mazhab"]
    @classmethod
    def from_config(cls, path=None) -> "SourceCapabilities":
        # default path config/sources.json; reads source ids + enabled flags
    def decide(self, question: str) -> CapabilityDecision:
        # normalize: lowercase, strip ' and U+2019
        # mentioned  = sources whose alias appears in the question
        # available  = mentioned AND enabled
        # missing    = mentioned AND NOT enabled (or absent from config)
        # refusal    = mentioned non-empty AND available empty
```

Refusal reason (id, one message, naming the missing sources):
`"Sumber yang dimaksud belum tersedia di basis data saat ini: <names>.
Jawaban tidak dapat diberikan tanpa dalil dari sumber tersebut."`

Semantics proven against the golden set (`evaluation/questions.json`):

- **Q27** "Apa hukum wudhu menurut Fathul Mu'in?" → mentions only
  fathul_muin (disabled) → **refusal**.
- **Q28** "Bagaimana tata cara ibadah haji menurut kitab Fathul Qarib dan
  Fathul Mu'in?" → mentions both; fathul_qarib enabled → **no refusal**,
  `missing_sources=["Fathul Mu'in"]`; the answer is generated from Qarib
  evidence with a seeded limitation.
- **Q26-style** "Bagaimana pendapat kitab Fathul Qarib tentang najis?" →
  mentions only an enabled source → passthrough, no limitation.
- No kitab mention → passthrough (retrieval quality decides, not the gate).

### 5.3 Answer generator (Tasks 7.1 + 7.2)

- System prompt encodes §22 rules: answer only from provided evidence;
  never invent ayat/hadith/numbers/kitab titles/page numbers/ulama
  opinions; every section cites `evidence_id`s; if the evidence cannot
  answer the question, return the insufficiency shape (summary stating the
  database is insufficient, empty `sections`, conclusion restating it)
  instead of guessing; never infer a ruling from the absence of retrieval
  results; answer in the question's language.
- User message: the question + numbered evidence blocks —
  `EV-001 — <source_name> (<reference>) — <indonesian text>` (+ arabic
  when present). Evidence list bounded by the caller's pack.
- JSON-only output (`response_format={"type": "json_object"}` passed
  through the client), temperature 0.
- Parse with `parse_structured_answer`; on malformed output exactly one
  retry with a reinforced "respond with valid JSON only" message; a second
  failure raises `AnswerGenerationError`. Transport errors
  (`LLMTransportError`) propagate — never swallowed into a fake answer.

### 5.4 Verification

- **CitationValidator (deterministic, Task 7.4):** walks
  `answer.sections[]` and returns human-readable violations for:
  an `evidence_id` not present in the evidence pack; a section citing
  nothing.
- **ClaimVerifier (LLM, Task 7.3):** given question, evidence pack, and
  answer, requests JSON
  `{"verdict": "supported"|"unsupported"|"uncertain",
  "unsupported_claims": ["…"]}`. The prompt carries §22.5: never infer
  from the absence of retrieval results. One retry on malformed output;
  transport or repeated parse failure → `("inconclusive", [])`.

### 5.5 AnswerPipeline (composition + gates, Task 7.5)

```
AnswerPipeline.answer(question, evidences, *, language, conversation_id)
  1. SourceCapabilities.decide(question)
       refusal  → refusal AnswerResult, NO LLM call:
                  summary = reason, sections = [], conclusion = reason,
                  confidence "low", limitations = [reason],
                  verification status "passed" (nothing was generated)
       partial   → limitations seeded with
                   "<name> belum tersedia di basis data saat ini; jawaban
                   disusun hanya dari sumber yang tersedia." per missing name
  2. evidences empty → insufficiency refusal, NO LLM call
       ("Tidak ditemukan dalil pada basis data saat ini untuk pertanyaan
        tersebut.")
  3. AnswerGenerator.generate → StructuredAnswer
  4. CitationValidator.validate → citation_violations
  5. ClaimVerifier.verify → (verdict, unsupported_claims)
  6. Assemble AnswerResult:
       verification.status = "failed"  if citation_violations or unsupported
                                       claims
                            else "inconclusive" if verdict is "inconclusive"
                            else "passed"
       confidence          = "low"  if status failed/inconclusive, or refusal
                            else "medium" if verdict "uncertain"
                            else "high"
       verification failures append their issues to limitations
```

### 5.6 ConversationPipeline integration

- `ConversationPipeline.__init__` gains `answerer: AnswerPipeline | None
  = None` (keyword-only, default None).
- `TurnResult` gains `answer: AnswerResult | None = None`.
- With `answerer=None`, existing behavior and all current tests are
  unchanged. With `answerer` set, `ask()` calls
  `answerer.answer(question, evidences, language=language,
  conversation_id=conversation_id)` after the state update and stores it
  on `TurnResult.answer`. The ORIGINAL user question string is passed
  (traceability: `AnswerResult.question` is what the user asked), not the
  rewritten standalone form.

### 5.7 CLI

`scripts/ask_cli.py`, mirroring the wiring of
`scripts/evaluate_conversations.py` (config-driven Qdrant + default
retriever + ConversationPipeline + answerer). Flags: `--question "…"`
(one-shot) or `--conversation-id <id>` (interactive multi-turn),
`--base-url`, `--model`, `--top-k`, `--collection`. Prints the §23
answer, evidence list, and verification report. API key from the
environment.

## 6. Error handling

Carried from v1 unchanged: LLM transport errors propagate (fail fast);
malformed generator JSON gets one retry then `AnswerGenerationError`;
verifier failure degrades to `inconclusive` + `confidence "low"`; every
refusal still returns a fully populated `AnswerResult` so downstream
never sees a half-shaped object.

## 7. Testing (offline, fakes only)

Baseline before this week: 284 passed, 12 deselected. No new test may
require network, an API key, Qdrant, or model downloads.

| File | Coverage |
|---|---|
| `tests/test_llm_client.py` | env → request construction (monkeypatched env + stub SDK), missing key/model error, transport error wrapping, `response_format`/`temperature` passthrough |
| `tests/test_answer_models.py` | parse valid §23; missing/wrong-typed fields raise `AnswerValidationError`; empty sections list is valid |
| `tests/test_capability.py` | Q27 string → refusal; Q28 string → partial (missing_sources, no refusal); Qarib-only string → passthrough; no-mention → passthrough; case + curly-apostrophe (U+2019) variants; source absent from config treated as unavailable |
| `tests/test_answer.py` | §22 rules present in the prompt; JSON parse; insufficiency answer; malformed JSON retry; second failure raises `AnswerGenerationError`; transport error propagates |
| `tests/test_citation.py` | unknown `evidence_id` flagged; uncited section flagged; clean answer → no violations |
| `tests/test_verifier.py` | supported / unsupported / uncertain parsing; malformed retry; transport failure → `("inconclusive", [])`; §22.5 present in the prompt |
| `tests/test_answer_pipeline.py` | refusal short-circuit with NO LLM call; partial-limitation flow; empty-evidence refusal; full compose with fakes; status/confidence mapping; `ConversationPipeline` `answerer` integration and `TurnResult.answer` |
| `tests/test_ask_cli.py` | arg wiring + one-shot render with fakes (no network) |

Golden-set traceability: the Q27/Q28/Q29/Q30 question strings from
`evaluation/questions.json` are used verbatim as test inputs.

## 8. Deliverables

- `app/rag/{llm,answer_models,capability,answer,citation,verifier,pipeline}.py`
- `app/context/pipeline.py` — optional `answerer`; `TurnResult.answer`
- `scripts/ask_cli.py` + `tests/test_ask_cli.py`
- New tests per §7; fast suite green offline
- Report: `docs/superpowers/reports/2026-12-12-v2-week7-answer-verification-report.md`

## 9. Definition of done

- Fast suite green offline (`uv run pytest -m "not slow" -q`): baseline
  284 + the new tests, 12 deselected.
- Q27-shaped questions return a refusal naming the missing source with
  **no LLM call**; Q28-shaped return an answer citing Qarib evidence plus
  a limitation naming Fathul Mu'in (fake LLM).
- An answer citing a nonexistent `evidence_id` is flagged deterministically.
- No test requires network, an API key, Qdrant, or model downloads.
- Live `ask_cli` spot-check against a real endpoint + live Qdrant:
  attempted only if `OPENAI_API_KEY` is available in the environment;
  the outcome — or the documented reason it was skipped — lands in the
  week report.
