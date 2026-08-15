# Week 5 Design: Multi-Turn Context (Conversation State, Follow-Up Resolver, Standalone Question Generator)

Date: 2026-08-15
Status: Approved (design sections presented and user-approved 2026-08-15)

## Context

Weeks 1–2 delivered the Qdrant index (19,749 points: 6,236 quran_id + 6,236
quran_en + 7,277 bukhari, `intfloat/multilingual-e5-base`, 768-dim cosine).
Week 3 delivered the single-turn retrieval evaluation (25 golden questions,
dense-only baseline). Week 4 completed the pedoman §18–20 hybrid retrieval
(exact + BM25 + vector, server-side RRF fusion) with an A/B report
(recall@10: hybrid 0.253 vs dense 0.273 — hybrid currently underperforms;
Arabic 0/4 in all modes; near-duplicate narration crowding identified).

This design delivers the pedoman Week 5 scope (§29): conversation state,
follow-up resolver, and standalone question generator. It also backfills the
§16.1 Intent & Topic Classifier (the pedoman's Week 4 item that was never
built — Week 4 was consumed by §18–20). The §16.3 Context Resolver and
Conversation State, §16.4 Standalone Question Generator, and §24 re-retrieval
rules are implemented deterministically, consistent with weeks 1–4.

Mentor constraint remains: no LLM-generated religious text — every result
comes from the JSON source truth. Standing §16.3 rule: previous answers never
become source truth; state persists IDs and user-authored text only.

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Architecture | Thin orchestrator: `ConversationPipeline` in `app/context/pipeline.py` coordinates state → classify → resolve → rewrite → call the untouched `HybridRetriever.search()` → update state | Zero blast radius (92 tests + week 3/4 eval harness stay comparable); each unit testable in isolation; the pipeline is the future W8 API handler shape |
| Rewriter engine | Deterministic `RuleBasedRewriter` behind a `Rewriter` protocol | User decision (hybrid option): rules ship in W5, an LLM implementation can drop in later without touching the pipeline |
| Topic classification | Full §16.1 backfill: deterministic trilingual lexicon classifier (intent/topic/subtopic/issue/source_preference) | User decision (full backfill): powers `active_topic` and the Context Switch metric without an LLM |
| State storage | `ConversationStore` protocol + `JsonConversationStore`: one pretty-printed JSON file per `conversation_id` under `data/conversations/` (gitignored), atomic write (tmp + `os.replace`) | User decision: inspectable artifacts for eval/debug, survives restarts, W8-ready, zero new deps |
| Golden set | `evaluation/conversations.json`: ~12 conversations × 2–4 turns, 10 ID / 1 EN / 1 AR, covering anaphoric follow-ups, evidence references, context switches; per-turn expected kind/standalone/evidence IDs | User decision (~12 convs, mixed); feeds all six §28 metrics |
| Citation Correctness (W5) | ID-level checks: a turn's citations = the evidence IDs attached to that turn; correctness = every ID exists in the index and re-fetches to a payload matching source truth | User decision: answer-text citation checking is a W7 concern (answer generator) |
| Evidence-reference turns | No search query: resolve `last_evidence_ids` → direct point-ID re-fetch via a new `fetch_by_source_id` helper | §24: "Hadis yang tadi maksudnya apa?" → re-fetch the original record, don't re-search |
| Retrieval entry point | `HybridRetriever` untouched; pipeline calls it with the standalone (or raw) question | §17 keeps Context Resolver and Hybrid as separate stages; preserves week 4 comparability |
| File naming | `app/context/` modules `state.py`, `classifier.py`, `resolver.py`, `rewriter.py`, `pipeline.py` | Pedoman §15 lists `state.py`/`resolver.py`/`rewriter.py`; `classifier.py` and `pipeline.py` are the additions needed for §16.1 and orchestration |

## Architecture

### `app/context/state.py` — conversation state + store

- `class TurnRecord(pydantic.BaseModel)`: `turn_index: int`,
  `raw_question: str`, `language: str`, `classification: dict | None`,
  `detected_follow_up: bool`, `standalone_question: str | None`,
  `evidence_ids: list[str]`.
- `class ConversationState(pydantic.BaseModel)` — §16.3 schema + W5 mechanics:
  - `conversation_id: str`
  - `active_topic: str | None` (e.g. `"thaharah"`)
  - `active_issue: str | None` (e.g. `"water_impurity"`)
  - `active_sources: list[str]` (e.g. `["quran_id", "bukhari"]`)
  - `last_evidence_ids: list[str]` (e.g. `["quran:2:222", "bukhari:193"]`)
  - `turns: list[TurnRecord]` (append-only audit trail)
  - `created_at` / `updated_at: datetime`
- Invariant by design: no generated answer text is ever persisted — only IDs
  and user-authored text — so state can never become source truth.
- `class ConversationStore(Protocol)`:
  - `load(conversation_id: str) -> ConversationState | None`
  - `save(state: ConversationState) -> None`
  - `list_conversations() -> list[str]`
  - `delete(conversation_id: str) -> None`
- `class JsonConversationStore`: implements the protocol; root
  `data/conversations/`, one file `{conversation_id}.json` (pretty-printed,
  UTF-8); atomic write via tmp file + `os.replace`; auto-creates the directory
  on init.

### `app/context/classifier.py` — §16.1 Intent & Topic Classifier

- `class Classification(pydantic.BaseModel)`: `intent`, `topic`, `subtopic`,
  `issue`, `source_preference` — exactly the §16.1 fields.
- `class LexiconClassifier`:
  - `detect_language(question: str) -> str` — Arabic script → `ar`;
    ID/EN disambiguated by stopword hits (`apa|bagaimana|hukum|kalau|...` vs
    `what|how|if|about|...`); fallback `id` (corpus primary language).
  - `classify(question: str, *, language: str | None = None,
    previous_topic: str | None = None) -> Classification` — deterministic,
    ordered lexicon tables; a topic matches if any language's keyword hits:
    - Topic lexicon (~8 topics seeded from the golden corpus):
      `thaharah`, `shalat`, `puasa`, `zakat`, `haji`, `tauhid`, `muamalah`,
      `adab` — each with ID/EN/AR keyword sets (e.g. thaharah:
      `bersuci|wudhu|najis|air|hadas` / `purity|ablution|impurity` /
      `طهارة|وضوء|نجس`).
    - Subtopic lexicon nested under topics (e.g. thaharah → `wudhu`, `mandi`,
      `tayamum`, `water_impurity`).
    - `issue` = subtopic when known, else topic, else `None` (used verbatim as
      `active_issue`).
    - `intent` ∈ {`fiqh_question`, `evidence_lookup`, `context_switch`,
      `general_question`}: `evidence_lookup` from evidence-reference cues
      (`hadis/ayat ... tadi`, "the hadith you mentioned");
      `context_switch` when `previous_topic` is set and differs from the
      detected topic; `general_question` fallback.
    - `source_preference` ∈ {`quran`, `hadith`, `any`} from cues (`ayat`,
      `Al-Qur'an`, `Q.S.` → `quran`; `hadis|hadith|HR|حديث` → `hadith`); default
      `any`. Feeds `active_sources` bookkeeping only — no retrieval filtering
      in W5 (source filtering is the W8 API option).
- Determinism rule: first match by table order; table order = declared dict
  order; tested explicitly.

### `app/context/resolver.py` — follow-up detection + evidence reference resolution

- `class EvidenceReference(pydantic.BaseModel)`: `source_type: str`
  (`hadis` | `ayat` | `generic`), `cue_text: str` (the matched cue).
- `class ResolutionOutcome(pydantic.BaseModel)`:
  - `is_follow_up: bool`
  - `evidence_reference: EvidenceReference | None`
  - `resolution_kind: str` — `first_turn` | `anaphoric` |
    `evidence_reference` | `context_switch` | `standalone`
  - `resolved_evidence_ids: list[str]` (evidence-reference case only)
- `class ContextResolver`:
  - `resolve(question: str, state: ConversationState) -> ResolutionOutcome` —
    ordered rules, first hit wins:
    1. **Evidence reference** — patterns like
       `hadis|ayat|surat (yang) (tadi|tersebut|itu|sebelumnya)`,
       `kembalikan ke hadis tadi`, "the hadith you mentioned" — captures the
       source type and filters `state.last_evidence_ids` by `source_key`
       prefix when specific (`hadis` → only `bukhari:*` IDs; `ayat` → only
       `quran:*` IDs); `generic` → all IDs. Result:
       `resolution_kind="evidence_reference"`, `resolved_evidence_ids` =
       filtered list.
    2. **Anaphoric opener** — starts with a continuation cue: `kalau`,
       `bagaimana kalau`, `lalu`, `kemudian`, `kalau begitu`, `dan jika`,
       `bagaimana dengan` / "what if", "and if", "how about" / Arabic
       equivalents → `resolution_kind="anaphoric"`.
    3. **Ellipsis / short query** — token count ≤ 4 with no question word and
       no topic keyword → `anaphoric` (fragment follow-up, e.g.
       "Yang artinya apa?").
    4. **Otherwise** → `standalone`; if the classifier detected a topic
       differing from `state.active_topic` → `context_switch` (still a
       standalone turn, tracked for the Context Switch metric).
  - Pure function: no state mutation; the pipeline owns all writes.
- **Evidence reference resolution (§24)**: for evidence-reference turns the
  pipeline does not rewrite to a search query — it re-fetches each resolved ID
  directly from Qdrant via point-ID lookup. `app/retrieval/retriever.py` gains
  a small `fetch_by_source_id(source_id: str) -> RetrievalHit | None` helper
  (reusing the existing payload → `RetrievalHit` conversion); `HybridRetriever`
  is not otherwise modified. Retrieval-search is skipped for these turns; the
  metric checks the re-fetched payload matches source truth.

### `app/context/rewriter.py` — standalone question generator

- `class Rewriter(Protocol)`:
  `rewrite(question: str, outcome: ResolutionOutcome,
  classification: Classification, state: ConversationState) -> RewriteResult`
- `class RewriteResult(pydantic.BaseModel)`: `standalone_question: str | None`
  (None for first-turn/evidence-reference/standalone),
  `used_rule: str | None` (audit label like `"anaphora:kalau"`),
  `confidence: float` (1.0 for exact rule hits).
- `class RuleBasedRewriter` — deterministic templates by `resolution_kind`:
  - **`anaphoric`**: strip the continuation cue, then slot-fill. Previous
    turn's question stem = previous raw question minus trailing `?`, cut at the
    first conditional marker (`kalau|jika|apabila|if`); if no marker, the whole
    previous question is the stem. Two templates:
    - ID: `"{prev_stem} apabila {condition}?"` — e.g. Turn 1 "Bagaimana hukum
      air sedikit terkena najis?" + Turn 2 "Kalau tidak berubah warna dan
      baunya?" → "Bagaimana hukum air sedikit yang terkena najis apabila tidak
      berubah warna dan baunya?" (the §16.4 worked example).
    - EN: `"What is the ruling on {topic} if {condition}?"`
    - AR anaphora: conservative fallback — keep original question + append
      condition (Arabic morphology makes rule-based stemming risky).
  - **`evidence_reference`**: no standalone question (re-fetch path, §24).
  - **`context_switch` / `standalone` / `first_turn`**: pass through the raw
    question unchanged.
- **Standalone Question Correctness** (§28): judged against per-turn
  `expected_standalone` strings in the golden set, compared after normalization
  (lowercase, strip punctuation/whitespace) — exact match, with per-rule error
  analysis in the report (which templates fail).

### `app/context/pipeline.py` — orchestrator

- `class TurnResult(pydantic.BaseModel)`: `conversation_id`, `turn_index`,
  `resolution_kind`, `detected_follow_up`, `standalone_question`,
  `classification`, `evidence_ids`, `hits: list[RetrievalHit]`, `elapsed_ms`
  (returned, not persisted).
- `class ConversationPipeline`:
  - `__init__(self, store: ConversationStore,
    retriever: HybridRetriever, classifier: LexiconClassifier,
    resolver: ContextResolver, rewriter: Rewriter)` — `retriever` is the
    `HybridRetriever` instance (used for `search()` and for the
    `fetch_by_source_id` re-fetch path).
  - `ask(self, conversation_id: str, question: str) -> TurnResult` — per-turn
    flow (W5 slice of §17 order):
    1. **Load state** — `store.load(conversation_id)`; missing → fresh
       `ConversationState`.
    2. **Classify** — `classifier.classify(question, previous_topic=state.active_topic)`.
    3. **Resolve** — `resolver.resolve(question, state)`.
    4. **Rewrite** — `rewriter.rewrite(...)` → standalone question (or None).
    5. **Retrieve** — evidence-reference turns: `fetch_by_source_id` per
       resolved ID (order preserved, missing IDs dropped); all other turns:
       `hybrid_retriever.search(standalone_or_raw_question, top_k=10)` — every
       turn re-retrieves (§24).
    6. **Attach evidence** — turn's `evidence_ids` = resolved IDs
       (evidence-reference case) or top-k hit `source_id`s, deduped,
       capped at 10.
    7. **Update state** — context switch *replaces* topic/issue/sources (new
       topic wins); anaphoric follow-ups *inherit* them (no overwrite unless
       classification yields new values); evidence-reference turns change
       nothing except the appended turn record (`last_evidence_ids` stays as
       is — it is referenced, not replaced). `active_topic`/`active_issue`/
       `active_sources`/`last_evidence_ids` refreshed from this turn's
       classification + evidence; append `TurnRecord`; `store.save(state)`.

## Error handling

- Store IO failures raise; the eval CLI catches per-conversation and logs.
- No silent fallbacks: a failed turn aborts that conversation with a logged
  error, keeping metrics honest.
- Evidence-reference turns whose resolved IDs are absent from the index: those
  IDs are dropped from the turn's `evidence_ids` (counted in the Citation
  Correctness denominator); the turn still completes with an empty hit list and
  a logged warning.
- Qdrant unreachable → clear error + exit 1 (existing style).

## Golden set & evaluation

### `evaluation/conversations.json`

~12 conversations × 2–4 turns, hand-authored from source truth: 10 ID, 1 EN,
1 AR. Coverage matrix: ≥4 anaphoric chains, ≥3 evidence references, ≥3 context
switches. Per-turn schema:

```json
{
  "id": "conv-01-thaharah-air",
  "language": "id",
  "turns": [
    {
      "question": "Bagaimana hukum air sedikit terkena najis?",
      "expected_kind": "first_turn",
      "expected_follow_up": false,
      "expected_standalone": null,
      "expected_evidence_ids": ["quran_id:..."],
      "expected_topic": "thaharah"
    },
    {
      "question": "Kalau tidak berubah warna dan baunya?",
      "expected_kind": "anaphoric",
      "expected_follow_up": true,
      "expected_standalone": "Bagaimana hukum air sedikit yang terkena najis apabila tidak berubah warna dan baunya?",
      "expected_evidence_ids": ["bukhari:193"],
      "expected_topic": "thaharah"
    },
    {
      "question": "Hadis yang tadi maksudnya apa?",
      "expected_kind": "evidence_reference",
      "expected_follow_up": true,
      "expected_standalone": null,
      "expected_evidence_ids": ["bukhari:193"],
      "expected_topic": "thaharah"
    }
  ]
}
```

(`expected_topic` enables per-turn classifier accuracy analysis in addition to
the six §28 metrics.)

### `scripts/evaluate_conversations.py`

Mirrors the week 3/4 pattern: CLI against live Qdrant, runs
`ConversationPipeline.ask()` per turn, writes CSV artifacts to
`evaluation/results/`, prints the metric summary, no LLM.
`--conversation-id` flag for debugging single conversations.

### The six §28 metrics

| Metric | Computation |
|---|---|
| Follow-up Detection Accuracy | `expected_follow_up` vs `detected_follow_up`, over all turns |
| Standalone Question Correctness | normalized exact-match vs `expected_standalone`, over anaphoric turns only |
| Context Switch Accuracy | `expected_kind == "context_switch"` vs pipeline's `resolution_kind`, over switch/standalone turns |
| Evidence Reference Resolution Accuracy | resolved IDs == `expected_evidence_ids` (exact set), over evidence-reference turns |
| Retrieval Recall@10 after context resolution | `expected_evidence_ids ⊆` top-10 hit IDs, over retrieval turns (excludes evidence-reference turns) |
| Citation Correctness per turn | every `evidence_ids` entry exists in Qdrant and re-fetches to a payload whose `source_id` matches — ID-level (answer-text checking is W7) |

Targets (report guidance, not gates): the four detection/resolution metrics
should reach ≥0.9 (deterministic rules); recall@10 inherits week 4's baseline
(~0.25–0.27) — context resolution must not degrade it versus the same
questions asked standalone. Known week 4 ceiling (Arabic 0/4, near-dup
crowding) applies; findings feed V2 roadmap item #8.

## Testing

- `tests/test_state.py`: `JsonConversationStore` round-trip in `tmp_path`
  (save/load/list, pretty-printed JSON, atomic write leaves no tmp files);
  state invariant — no answer text field exists on `TurnRecord`.
- `tests/test_classifier.py`: language detection (AR script, ID vs EN
  stopwords); topic/subtopic/issue mapping across ID/EN/AR; intent
  (`fiqh_question`, `evidence_lookup`, `context_switch` with
  `previous_topic`, `general_question`); `source_preference`; first-match
  determinism and table-order stability.
- `tests/test_resolver.py`: parametrized rule table — evidence references
  (hadis/ayat/generic + `last_evidence_ids` filtering by prefix), anaphoric
  openers (ID/EN/AR), ellipsis short queries, standalone + context switch;
  purity (state not mutated).
- `tests/test_rewriter.py`: §16.4 worked example verbatim; prev-stem
  extraction with/without conditional markers; EN template; AR conservative
  fallback; pass-through kinds; `used_rule` labels.
- `tests/test_pipeline.py`: fake retriever + fake store — first turn, anaphoric
  chain, evidence-reference re-fetch path (search not called), context switch
  replaces topic, state persistence after each turn, `TurnResult` shape.
- `tests/test_retriever_fetch.py`: `fetch_by_source_id` hit/miss against a
  fake client; reuse of payload→hit conversion.
- Eval CLI + live-Qdrant tests marked `slow` (gated by `RUN_SLOW=1`, existing
  pattern). ~40–50 new tests expected.
- `uv run pytest -m "not slow"` green.

## Risks

- Hand-authored golden set is the single largest effort item; mitigated by
  authoring from source truth (JSON files) so `expected_evidence_ids` are real
  corpus IDs, and by the `--conversation-id` debug flag.
- Rule-based rewriter brittleness on unseen phrasing — accepted; the §28
  Standalone Correctness metric + per-rule error analysis in the report show
  exactly which templates fail, and the `Rewriter` protocol leaves the door
  open for an LLM implementation (user-approved hybrid decision).
- Lexicon classifier coverage is corpus-seeded; topics outside the lexicon fall
  to `general_question` — reported honestly, not guessed.
- Week 4's recall baseline is low; the W5 claim is "context resolution does not
  degrade single-turn recall", not "context improves recall".

## Definition of Done (Week 5)

- `app/context/` (state, classifier, resolver, rewriter, pipeline) in place
  with tests; `fetch_by_source_id` added to the retriever.
- `evaluation/conversations.json` authored: ~12 conversations, coverage matrix
  satisfied, all `expected_evidence_ids` verified against source truth.
- `scripts/evaluate_conversations.py` produces the six §28 metrics + CSV
  artifacts in `evaluation/results/`.
- `pytest -m "not slow"` green.
- Week 5 report + retrospective committed under `docs/superpowers/reports/`.
- No LLM-generated religious text anywhere; state files contain IDs and
  user-authored text only.
