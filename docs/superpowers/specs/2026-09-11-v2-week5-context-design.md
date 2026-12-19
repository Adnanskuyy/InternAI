# v2 Week 5 Design: Multi-Turn Context (Conversation State, Follow-Up Resolver, Standalone Question Generator)

Date: 2026-09-11
Status: Approved (design presented and user-approved 2026-09-11)

## Context

Weeks 1–4 of the v2 rebuild are complete. Week 4 delivered the graded-retrieval
baseline (default: dense `intfloat/multilingual-e5-base`, no expansion, no
translation) and the stateless §16.1 Intent & Topic Classifier
(`app/rag/query_analyzer.py` + `config/topics.json`). The corpus now lives in
`islamic-sources-v3-kitab` (14,403 points: 6,236 quran + 7,277 bukhari + 890
kitab). W4.2's Arabic-normalization experiment was explicitly not adopted;
its source-aware-kitab-fusion recommendation is deferred to W6.

v1 built Week 5 once (spec `2026-08-15-islamic-rag-week5-context-design.md`,
report `2026-08-15-week5-context-report.md`). v2 adapts that design to the
rebuilt architecture. This spec covers the pedoman §29 Week 5 scope:
conversation state (§16.3), context resolver (§§16.3, 24), standalone question
generator (§16.4), and the §28 context metrics — deterministic, no LLM.

Standing constraints: `source_truth/` is read-only; no LLM-generated religious
text; previous answers never become source truth — conversation state persists
IDs and user-authored text only.

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Scope | Context only (5.1–5.4). Kitab dilution/fusion stays in W6 | User decision; keeps the milestone boundary |
| Architecture | Thin orchestrator `ConversationPipeline` over an untouched `BalancedRetriever` (only a new `fetch_by_source_id` method) | Zero blast radius; each unit testable; the pipeline is the W8 API handler shape |
| Classifier | Reuse `app/rag/query_analyzer.py`; extend `config/topics.json` with optional subtopic lexicons and populate `subtopic`/`issue` | User decision; makes `active_issue` real per §16.3 without new modules |
| State storage | `ConversationStore` protocol + `JsonConversationStore`: one pretty JSON per `conversation_id` under `data/conversations/` (gitignored), atomic write (tmp + `os.replace`) | Inspectable artifacts, restart-safe, W8-ready, zero new deps |
| State models | Frozen-style dataclasses + explicit `to_dict`/`from_dict` | v2 house style (`RetrievalHit`, `QueryAnalysis`); no pydantic in the retrieval layer |
| Golden set | Refresh the existing `evaluation/conversations.json` (12 conversations / 35 turns) rather than re-author | User decision: v1 coverage survives; IDs must be re-validated against `islamic-sources-v3-kitab` |
| Evidence-reference metric | Mechanical: resolved IDs are scored against the previous turn's ACTUAL `last_evidence_ids` filtered by reference type. Golden encodes `expected_reference_type` (`hadis`/`ayat`/`generic`) | User decision; v1's golden-ID equality conflated resolver correctness with retrieval recall (0/6) |
| Evidence-reference turns | No search query: resolve `last_evidence_ids` → re-fetch each ID via `fetch_by_source_id`; `last_evidence_ids` unchanged | §24: "Hadis yang tadi maksudnya apa?" → re-fetch the record, don't re-search |
| Rewriter engine | Deterministic `RuleBasedRewriter` behind a `Rewriter` protocol seam | Rules ship now; an LLM implementation can drop in later without touching the pipeline |
| Citation Correctness (W5) | ID-level: every cited ID re-fetches from the index with a matching `source_id` | Answer-text citation checking is W7 |
| Evaluation entry point | `scripts/evaluate_conversations.py` mirroring `scripts/evaluate_retrieval.py` conventions; two report runs on `islamic-sources-v3-kitab`: default dense e5-base + opt-in `--ar-translate en` anchor | W4 default; W4.2 found ar-translate en the best ar configuration (opt-in, not default) |

## Architecture

### `app/context/state.py` — conversation state + store

- `@dataclass TurnRecord`:
  - `turn_index: int`
  - `question: str` (user-authored text only)
  - `standalone_question: str | None` (None when no rewrite)
  - `resolution_kind: str`
  - `reference_type: str | None` (`hadis`/`ayat`/`generic` for evidence references)
  - `evidence_ids: list[str]` (the turn's shown evidence)
  - `topic: str | None`, `issue: str | None`, `sources: list[str]` (active values after the turn)
  - `to_dict()` / `from_dict()` helpers (dataclasses.asdict + explicit construction).
- `@dataclass ConversationState` — §16.3 schema + W5 mechanics:
  - `version: int = 1`
  - `conversation_id: str`
  - `active_topic: str | None`
  - `active_issue: str | None`
  - `active_sources: list[str]`
  - `last_evidence_ids: list[str]`
  - `turns: list[TurnRecord]` (append-only audit trail)
  - `to_dict()` / `from_dict()`.
- Invariant by design: no generated answer text is ever persisted — only IDs and
  user-authored text — so state can never become source truth. Guarded by test.
- `class ConversationStore(Protocol)`:
  - `load(conversation_id: str) -> ConversationState | None`
  - `save(state: ConversationState) -> None`
  - `delete(conversation_id: str) -> None`
  - `list_conversations() -> list[str]`
- `class JsonConversationStore(root: Path = Path("data/conversations"))`:
  implements the protocol; file `{conversation_id}.json`, pretty-printed UTF-8
  (`ensure_ascii=False`); atomic write via tmp file + `os.replace`; creates the
  root on init. `conversation_id` must be non-empty and contain no path
  separators or `..` (rejected with `ValueError`).

### `app/context/resolver.py` — follow-up detection + evidence reference resolution

- `@dataclass ResolutionOutcome`:
  - `is_follow_up: bool`
  - `resolution_kind: str` — `first_turn` | `anaphoric` | `evidence_reference` | `context_switch` | `standalone`
  - `reference_type: str | None` — `hadis` | `ayat` | `generic` (evidence-reference case only)
  - `resolved_evidence_ids: list[str]` (evidence-reference case only; ordered, filtered)
  - `matched_cue: str | None` (audit)
- `class ContextResolver`:
  - `resolve(question: str, state: ConversationState, classification: QueryAnalysis) -> ResolutionOutcome`
  - Ordered rules, first hit wins (pure; no mutation):
    1. **First turn** — `state.turns` empty → `first_turn`, `is_follow_up=False`.
    2. **Evidence reference** — a typed source noun (`hadis|hadits|hadith|sunnah` → `hadis`;
       `ayat|ayah|verse|quran|qur'an|al-qur'an|surat|surah` → `ayat`) followed within
       60 characters by a deictic (`tadi|tersebut|itu|barusan|sebelumnya|mentioned`);
       the window excludes sentence punctuation (`?`, `!`, `.`) and newlines,
       or a generic deictic (`yang tadi|yg tadi|tersebut tadi|tadi itu`) when no typed
       match. Result: `resolution_kind="evidence_reference"`, `is_follow_up=True`,
       `reference_type`, `resolved_evidence_ids` = `state.last_evidence_ids` filtered by
       prefix (`hadis` → `bukhari:*`; `ayat` → `quran:*`; `generic` → all), order preserved.
    3. **Anaphoric opener** — question (lowered, left-stripped) starts with a continuation
       cue. ID: `kalau`, `jika`, `apabila`, `lalu`, `kemudian`, `dan jika`,
       `bagaimana kalau`, `bagaimana jika`, `kalau begitu`, `bagaimana dengan`.
       EN: `what if`, `and if`, `how about`, `what about`, `if `, `then `.
       AR: `ماذا لو`, `وإذا`, `إذا`, `ثم`, `طيب`. →
       `resolution_kind="anaphoric"`, `is_follow_up=True`.
    4. **Ellipsis** — ≤ 4 word tokens, contains a question word
       (`apa|bagaimana|berapa|siapa|mengapa|kenapa|what|how|why|which|ما|ماذا|كيف|لماذا`),
       and `classification.topic is None` → `anaphoric`. Short topic-less question
       fragments such as "Dan berapa lama?" are follow-ups; short topic-less
       non-questions such as "Ceritakan sejarah nabi" stay standalone.
    5. **Standalone / context switch** — `classification.topic` set and different from
       `state.active_topic` → `context_switch`; otherwise → `standalone`. Both
       `is_follow_up=False`.

### `app/context/rewriter.py` — standalone question generator

- `@dataclass RewriteResult`: `standalone_question: str | None`,
  `used_rule: str | None`, `confidence: float`.
- `class Rewriter(Protocol)`: `rewrite(question, resolution, state, language) -> RewriteResult`.
- `class RuleBasedRewriter` (deterministic; language from `detect_language(question)`):
  - previous question stem = last `TurnRecord.question` minus trailing punctuation,
    cut at the first conditional marker (`kalau|jika|apabila|if`, word-boundary,
    case-insensitive); condition = current question with the matched opener removed
    and trailing punctuation stripped.
  - **anaphoric**:
    - ID (`id`): `"{prev_stem} apabila {condition}?"`
    - EN (`en`): `"{prev_stem} if {condition}?"`
    - AR (`ar`): `"{prev_stem} إذا {condition}؟"`
    - `used_rule` = `anaphoric:id|en|ar`, confidence 1.0.
  - **evidence_reference / first_turn / standalone / context_switch**: no rewrite —
    `standalone_question=None`; the pipeline searches the raw question.
- `normalize_standalone(text: str) -> str`: lowercase, collapse whitespace, strip
  leading/trailing whitespace and trailing `?`/`؟`/`!`/`.` (both golden and actual
  sides go through it).
- Documented Pedoman deviations (carried from v1): D1 no `"yang"` insertion, D6 no
  condition reordering relative to the §16.4 worked example. The templates measured
  11/11 standalone correctness in v1; the golden set pins their exact output.

### `app/context/pipeline.py` — orchestrator

- `@dataclass TurnResult`: `conversation_id`, `turn_index`, `resolution_kind`,
  `detected_follow_up`, `standalone_question`, `reference_type`,
  `resolved_evidence_ids`, `evidence_ids`, `last_evidence_ids`
  (state value after the turn), `classification: QueryAnalysis`,
  `hits: list[RetrievalHit]`, `elapsed_ms: float`.
- `class ConversationPipeline`:
  - `__init__(self, retriever, store, topics, *, top_k=10)` — `retriever` is a
    `BalancedRetriever` (duck-typed: `search()` + `fetch_by_source_id()`),
    `topics` the dict from `load_topics()`.
  - `ask(self, conversation_id: str, question: str) -> TurnResult` — W5 slice of
    the §17 order:
    1. **Load state** — `store.load(conversation_id)`; missing → fresh
       `ConversationState(conversation_id=...)`.
    2. **Classify** — `classify_query(question, topics)`.
    3. **Resolve** — `ContextResolver().resolve(question, state, classification)`.
    4. **Rewrite** — `RuleBasedRewriter().rewrite(question, resolution, state, detect_language(question))`.
    5. **Retrieve** — evidence-reference: `fetch_by_source_id` per resolved ID
       (order preserved, missing IDs dropped, warning logged); all other turns:
       `retriever.search(standalone_question or question, top_k=self._top_k)` —
       every turn re-retrieves (§24).
    6. **Attach evidence** — deduped `source_id`s, capped at 10 (evidence-reference
       `evidence_ids` = successfully fetched IDs in resolution order).
    7. **Update state** and append `TurnRecord`; `store.save(state)`.

| resolution_kind | active_topic / active_issue | active_sources | last_evidence_ids |
|---|---|---|---|
| `first_turn` | from classification | from `source_preference` | turn `evidence_ids` |
| `context_switch` | replace from classification | replace from `source_preference` | turn `evidence_ids` |
| `anaphoric` | inherit | inherit | turn `evidence_ids` |
| `standalone` | inherit | inherit | turn `evidence_ids` |
| `evidence_reference` | inherit | inherit | unchanged |

`TurnRecord.topic/issue/sources` snapshot the post-turn active values.

### `app/rag/query_analyzer.py` + `config/topics.json` — subtopic extension

- `topics.json` entries gain an optional `"subtopics": {"<key>": [keywords...]}`.
- `load_topics` validates: subtopics, when present, must be a non-empty dict of
  non-empty keyword lists of non-empty strings. Existing validation unchanged.
- `classify_query`: after the topic match, the first subtopic keyword hit (same
  `_keyword_hits` matching: Arabic substring, Latin word-boundary) sets
  `subtopic = issue = key`; no hit → both `None`.
- `QueryAnalysis.subtopic` / `.issue` widen from `None` to `str | None`; field order
  and `as_dict()` keys are unchanged.
- Draft subtopic keys (exact keyword lists pinned in the implementation task):
  thaharah `{wudhu, water_impurity, tayamum}`, salat `{prayer_steps,
  prayer_omission, missed_rakat}`, zakat `{zakat_fitrah, zakat_recipients,
  zakat_currency}`, sawm `{fast_invalidators, forgetful_eating}`, hajj
  `{hajj_obligation, hajj_pillars}`, aqidah `{tawhid, shirk}`, muamalah `{riba}`,
  akhlak `{parents, repentance}`.

### `app/retrieval/base.py` + `app/retrieval/balanced.py` — direct fetch

- `HitOrigin` widens to `Literal["exact", "dense", "sparse", "fetch"]`.
- `BalancedRetriever.fetch_by_source_id(source_id: str) -> RetrievalHit | None`:
  point-ID lookup via `point_id(source_id)`, returns
  `RetrievalHit(..., score=1.0, rank=0, origin="fetch", payload=...)` or `None`.
  The exact-hit detection loop is refactored to use it. No other retriever change.

## Error handling

- Store IO failures raise; the eval CLI catches per conversation, logs, and
  skips that conversation (metrics stay honest; the run continues).
- Qdrant unreachable / golden-ID preflight failure → clear error + exit 1.
- Evidence-reference IDs absent from the index are dropped from `evidence_ids`
  (they remain in `resolved_evidence_ids`, so the citation metric counts them as
  failures); the turn still completes.
- `TranslationError` propagates (existing eval convention: exit 1).

## Golden set refresh (`evaluation/conversations.json`)

Keep the 12 conversations / 35 turns and coverage matrix (12 first_turn, 11
anaphoric, 6 evidence_reference, 3 standalone, 3 context_switch; 10 ID / 1 EN /
1 AR). Per-turn schema:

```json
{
  "question": "...",
  "expected_kind": "first_turn|anaphoric|evidence_reference|context_switch|standalone",
  "expected_follow_up": false,
  "expected_standalone": "..." | null,
  "expected_reference_type": "hadis|ayat|generic" | null,
  "expected_evidence_ids": ["..."],
  "expected_topic": "..." | null
}
```

Refresh rules:
- `expected_topic` re-mapped to v2 topic keys: puasa→`sawm`, tauhid→`aqidah`,
  haji→`hajj`, shalat→`salat`, adab→`akhlak`, taubat→`akhlak` (analysis column
  only; not a §28 metric).
- `expected_reference_type` added: 5 × `hadis`, 1 × `ayat` (conv-01/02/03/07/10
  turns → `hadis`; conv-08 turn 4 → `ayat`).
- `expected_standalone` regenerated from the v2 templates (ID/EN/AR strings
  pinned in the golden commit). All other turns keep `expected_standalone: null`.
- `expected_evidence_ids` kept as advisory on evidence-reference turns (they no
  longer gate the mechanical resolution metric) and authoritative on retrieval
  turns.
- Every `expected_evidence_ids` entry must exist in
  `islamic-sources-v3-kitab` (scroll-based preflight in the eval CLI + a
  `RUN_SLOW` test). A fast schema test validates fields, kinds, reference types,
  and standalone-null rules.

## Evaluation

### `evaluation/context_metrics.py` — pure helpers

- `expected_reference_ids(last_evidence_ids, reference_type) -> list[str]`
  (prefix filter: hadis→`bukhari:`, ayat→`quran:`, generic→all; order preserved).
- `evidence_reference_matches(resolved_ids, reference_type, previous_last_ids) -> bool`
  (set equality against `expected_reference_ids`).
- `standalone_matches(actual, expected) -> bool` (`normalize_standalone` both sides).
- `RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}`.
- Unit-tested in isolation; the CLI composes them into the six metrics.

### `scripts/evaluate_conversations.py`

Mirrors `scripts/evaluate_retrieval.py` (PROJECT_ROOT bootstrap, Qdrant
reachability check, CSV writing, `[eval] ...` console style, `--tag` default
`w5`). Defaults: `--collection islamic-sources-v3-kitab`,
`--out-dir evaluation/results/v2/week5-context`, `--store-dir data/conversations`
(gitignored), `--top-k 10`. Flags: `--mode {dense,sparse,dense+sparse}`,
`--expansion {none,sparse}`, `--ar-translate {none,id,en}`,
`--norm-ar {off,light,full}`, `--dense-model {e5-base,bge-m3}`,
`--conversation-id`, plus `--url`, `--conversations`, `--topics`, `--synonyms`. Fresh state per run: each
conversation's state file is deleted before it runs. Preflight: scroll the
collection and assert every golden `expected_evidence_ids` exists (exit 1 with
the missing list otherwise).

The six §28 metrics (each = ok/total, skipped when total is 0):

| Metric | Computation |
|---|---|
| `follow_up_detection_accuracy` | `detected_follow_up == expected_follow_up`, all turns |
| `standalone_question_correctness` | `standalone_matches`, turns with `expected_standalone` |
| `context_switch_accuracy` | `resolution_kind == expected_kind`, turns with `expected_kind ∈ (context_switch, standalone)` |
| `evidence_reference_resolution_accuracy` | `reference_type` match AND `evidence_reference_matches(resolved, expected_type, previous turn's actual last_evidence_ids)`, evidence-reference turns |
| `recall_at_10_after_resolution` | `expected_evidence_ids ⊆` top-10 hit IDs, retrieval turns (evidence-reference excluded). Per-turn CSV also records informational raw-question recall for anaphoric turns |
| `citation_correctness_per_turn` | denominator = `resolved_evidence_ids` (evidence-reference) else `evidence_ids`; numerator = IDs that re-fetch with a matching `source_id` |

Outputs per run: `{date}-{tag}-{slug}-summary.csv`,
`{date}-{tag}-{slug}-per-turn.csv` where slug composes mode / ar-translate /
norm-ar / dense-model; the summary rows include the collection and retriever
config. Two report runs:
1. default: `--mode dense --ar-translate none` (W4 default);
2. anchor: `--mode dense --ar-translate en` (opt-in, best W4.2 ar config).

Report: `docs/superpowers/reports/2026-09-11-v2-week5-context-report.md` with
the metric table, comparison against v1's W5 numbers, per-language and per-kind
breakdowns, deviations (D1/D6), limitations, and W6 hand-off notes.

## Testing

- `tests/test_context_state.py`: store round-trip in `tmp_path`
  (save/load/delete/list), pretty UTF-8 JSON, atomic write leaves no tmp files,
  invalid `conversation_id` rejected, serialized keys contain no answer text
  (invariant).
- `tests/test_context_resolver.py`: parametrized rule table — typed and generic
  evidence references with prefix filtering (including empty `last_evidence_ids`),
  anaphoric openers across ID/EN/AR, ellipsis, first turn, context switch,
  standalone; purity (state not mutated).
- `tests/test_context_rewriter.py`: ID template on the §16.4-shaped example
  (golden conv-02 turn 2), EN template, AR template, prev-stem cutting at
  conditional markers, opener stripping, `normalize_standalone`,
  pass-through/evidence-reference → None, `used_rule` labels.
- `tests/test_context_pipeline.py`: in-memory fake store + duck-typed fake
  retriever — per-kind flow, state transitions (switch replaces, anaphoric
  inherits, evidence-reference leaves `last_evidence_ids`), cap 10, evidence
  reference performs no `search()` and preserves order, missing IDs dropped;
  one integration test with `QdrantClient(":memory:")` + `StubDense` exercising
  the fetch path.
- `tests/test_query_analyzer.py` (extend): subtopic hits ID/EN/AR, first-match
  order, no-hit → None, bad-schema rejection.
- `tests/test_balanced.py` (extend): `fetch_by_source_id` hit/miss + `origin
  == "fetch"`.
- `tests/test_conversations_golden.py`: fast schema/rules validation;
  `RUN_SLOW` corpus-ID validation against the live collection.
- `tests/test_context_metrics.py`: prefix filtering, set comparison with
  order-insensitive equality, normalization, kind constants.
- `tests/test_evaluate_conversations_cli.py`: offline argument/validation
  helpers mirroring `tests/test_evaluate_cli.py` conventions.

## Out of scope

Kitab pool cap / source-aware fusion (W6), reranker and evidence builder (W6),
answer generation and claim verification (W7), FastAPI `/api/v1/ask` (W8),
LLM-based resolver/rewriter (protocol seam exists, not implemented).

## Risks and limitations

- The Arabic conversation has only 2 turns; per-language claims are anecdotal.
- Standalone Question Correctness is an exact-match regression on rule output,
  not a semantic quality judgment (golden strings are template-generated).
- The mechanical evidence-reference metric can pass trivially when the previous
  turn's filtered list is empty; the report will flag occurrences.
- `expected_topic` is an analysis column; classifier accuracy is not one of the
  six §28 metrics.
