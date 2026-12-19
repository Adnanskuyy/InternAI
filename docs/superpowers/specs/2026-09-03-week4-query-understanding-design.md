# Week 4 — Query Understanding: Design

**Date:** 2026-09-03
**Status:** Approved (user reviewed in session; Approach A — pure modules + sparse-only expander hook; py-googletrans for the Arabic experiment per mentor)
**Pedoman refs:** §16 (§16.1 classifier, §16.2 terminology), §17 (pipeline order context), §29 W4
**8-week plan refs:** Tasks 4.1–4.5
**Week 3 carry-overs consumed:** Task 0 closes all W3 deferrals (leading-zero refs, ambiguous-alias warning + fall-through probe, exact self-dedupe, detector built once in the eval CLI, ar/en smoke queries, pristine fast suite, structural minors).

## Goal

Deliver Week 4 of the v2 rebuild: the §16.1 intent & topic classifier, the §16.2
terminology/synonym normalizer with a corpus-verified dictionary, query expansion
wired into the sparse path only (v1 F4), per-language query routing measured at
runtime, and the mentor-directed Arabic translation experiment (py-googletrans)
compared against the 0.000 direct-ar baseline row — all TDD, closed by the
Task 4.5 A/B matrix and a report.

Baseline being compared against (W3 committed CSVs, graded golden set, top_k=10,
mode=dense, golden-language routing): id recall@10 0.389 / nDCG@10 0.251 / MRR@10
0.272; en 0.333 / 0.279 / 0.215; ar 0.000 across every metric.

## Non-goals

- No RRF/weighted fusion, reranking, or Evidence Objects — Week 6.
- No conversation state, context resolver, or standalone question generator — Week 5 (§16.3–16.4).
- No answer-side back-translation — Week 7 (the mentor's "translate back" step).
- No subtopic/issue population in the classifier (user-approved minimal scope); W5 consumes topic/issue.
- No retrieval-behavior wiring of `source_preference` (recorded in eval output only).
- Expansion never touches the dense path — structurally enforced (v1 F4: dictionary expansion degraded dense recall; not re-measured, decision carried).
- No LLM-generated religious text; translation output is query-side only, never shown as answer content.
- No change to `source_truth/` (read-only, §3), the index schema, or W2/W3 contracts.

## Key decisions

1. **Approach A (user-approved):** new `app/rag/` package of pure, single-purpose
   modules; `BalancedRetriever` gains one small hook
   (`sparse_query_transformer: Callable[[str], str] | None`); the W3
   all-paths `query_transformer` stays for translation. W5's standalone-question
   generator slots in as another transformer without re-architecture.
2. **Rule-based minimal classifier (§16.1).** Deterministic lexicon matching —
   no LLM, no network, fully testable. `subtopic`/`issue` stay `null`;
   `source_preference` is recorded, not wired into retrieval filtering.
3. **Verified dictionary (§16.2).** `config/synonyms.json` (14 groups from v1)
   is extended to 20 groups covering golden-set and conversation topics; a fast
   corpus-attestation test asserts every ID/AR/EN variant occurs in the source
   corpus (streaming the W1 adapters — offline, no server). Entries that do not
   occur are replaced with corpus-attested variants. That is the pedoman's
   "dictionary terverifikasi" enforced by CI.
4. **Expansion feeds the sparse path only** (v1 F4, pedoman §16.2). The hook is
   applied to whatever text reaches `BM25Retriever` (i.e., post all-paths
   transformer); dense and exact keep the original query. Default `None` keeps
   W3 behavior byte-identical.
5. **Routing A/B measures runtime behavior.** W3 shipped routing + minimal
   detection; W4 measures it: `--lang-source {golden,detected}` — `golden` uses
   the questions.json language (baseline behavior), `detected` runs
   `detect_language()` per query (what runtime will do). Per-language detection
   accuracy is reported; misrouting found here is fixed minimally (stopword
   sets), measured — no speculative redesign.
6. **py-googletrans 4.0.2 for the Arabic experiment (mentor's choice).**
   - One bulk `translate([...])` call inside a single
     `async with Translator()` session; `src="ar"` passed explicitly (language
     is already known from the router; auto-detect is not trusted on short
     queries); `service_urls=["translate.googleapis.com"]` (token-less standard
     endpoint, upstream issue #234) for stability.
   - Async→sync bridge: the eval CLI pre-translates all Arabic queries in one
     `asyncio.run()` and builds a `{query: translation}` cache; the sync
     transformer callable is a pure dict lookup (`lang=="ar"` →
     `(cache[text], dest)`, everything else passes through). No per-query event
     loops, no event-loop churn.
   - Cache committed as `evaluation/results/<date>-w4-ar-translations-<dest>.json`
     (UTF-8, with `src`/`dest` provenance) — traceable MT artifacts, offline
     re-runs, no Arabic ever printed to the cp1252 console.
   - **No silent fallback:** a failed translation raises `TranslationError`;
     the eval CLI exits 1 with the cause. A silent "use the original query"
     would contaminate the A/B result.
   - Lazy import + stubbed transport: the fast suite never imports googletrans
     or touches the network.
   - Dependency: `uv add googletrans` (4.0.2; sole new transitive dep chain is
     `httpx[http2]`→`h2`; httpx already present via qdrant-client).
7. **7-run A/B matrix (Task 4.5, user-approved).** All runs via new eval CLI
   flags; W3's golden-language dense CSVs are the baseline; guardrail enforced
   (dense stays default unless a config beats it on graded nDCG@10):

   | slug | flags |
   |------|-------|
   | `dense-detected` | `--lang-source detected` |
   | `sparse` | `--mode sparse` |
   | `dense-sparse` | `--mode dense+sparse` |
   | `sparse-expanded` | `--mode sparse --expansion sparse` |
   | `dense-sparse-expanded` | `--mode dense+sparse --expansion sparse` |
   | `dense-ar-id` | `--ar-translate id` |
   | `dense-ar-en` | `--ar-translate en` |

   Defaults: `--mode dense --lang-source golden --expansion none --ar-translate none`.
   The `--ar-translate` runs change only ar rows (id/en rows pass through —
   expected identical to baseline; serves as a sanity check). Dense+expansion is
   deliberately unmeasurable: the wiring makes it structurally impossible.
8. **Task 0 closes all W3 carry-overs** (see W3 report "Carry-overs"): each is a
   small fix + test, executed before Tasks 4.1–4.5.
9. **Eval I/O conventions (W2/W3 style).** ASCII-only console (no Arabic to the
   cp1252 console); UTF-8 CSV/JSON artifacts; new W4 filenames
   `<date>-w4-<slug>-{summary,per-question,exact-ref}.csv`; per-question CSV
   gains `detected_lang`, `intent`, `topic` columns (W4 schema; W3 files
   unchanged). `main()` stays importable for fast tests.
10. **Pipeline order respected (§17).** Exact detection runs on the original
    text before any transformation (W3 decision); classification/normalization
    are query-side understanding stages that do not reorder retrieval internals.

## Modules

```text
app/rag/
├── __init__.py
├── query_analyzer.py   # §16.1: QueryAnalysis, classify_query, load_topics
├── terminology.py      # §16.2: load_synonyms, expand_query
└── translation.py      # TranslationError, GoogleTranslateTransformer, translate_batch
app/retrieval/
├── exact.py            # + leading-zero canonicalization, ambiguous-alias warning
├── balanced.py         # + sparse_query_transformer hook, exact self-dedupe
├── base.py             # origin -> Literal; ROUTABLE_LANGS aliases LANGS
└── language.py         # Arabic regex extended to full Arabic script blocks
config/
├── synonyms.json       # extended ~14 -> 20 verified groups
└── topics.json         # NEW: topic -> {keywords: [...], sources: [...]}
evaluation/
└── reference_queries.json  # + 'Bukit 15' negative probe (ambiguous fall-through)
scripts/
└── evaluate_retrieval.py   # + --lang-source, --expansion, --ar-translate; detector-once
tests/
├── test_query_analyzer.py, test_terminology.py (incl. corpus attestation),
│   test_translation.py                                   (new)
└── test_exact.py, test_balanced.py, test_language.py, test_reference_queries.py,
    test_evaluate_cli.py, test_retrieval_real.py          (extended)
pyproject.toml            # + filterwarnings (qdrant version-check), googletrans dep
```

### `app/rag/query_analyzer.py` (§16.1)

- `@dataclass(frozen=True) QueryAnalysis: intent, topic, subtopic=None,
  issue=None, source_preference=None` — exactly the §16.1 JSON shape
  (`asdict()` for the eval CSV).
- `load_topics(path) -> dict[str, TopicEntry]` with loud schema guard
  (`ValueError` on malformed shape — W2 CLI style). `config/topics.json`:
  ~8 fiqh topics (`thaharah, salat, zakat, sawm, hajj, aqidah, muamalah,
  akhlak`), each with ID/AR/EN `keywords` (seeded from synonyms.json, the
  golden set, and `data/conversations/`) and `sources` (e.g.
  `["quran","bukhari"]`).
- `classify_query(query, topics) -> QueryAnalysis`: case-insensitive
  word-boundary match for Latin keywords, substring match for Arabic; any hit →
  `intent="fiqh_question"` + `topic` + `source_preference` from the matched
  topic; no hit → `intent="other"`, topic `null` (first match wins on multiple
  hits — deterministic iteration order). No LLM, no network.

### `app/rag/terminology.py` (§16.2)

- `load_synonyms(path) -> dict[str, list[str]]` with loud schema guard.
- `expand_query(query, synonyms) -> str`: for each canonical term present in
  the query (word-boundary, case-insensitive), append its variants (deduped,
  original wording untouched) — v1 expander semantics. Callers may pass a
  partial binding synonyms for the retriever hook.
- `config/synonyms.json` extension candidates: riba, najis, taubat/tawbah,
  rukun Islam/arkan, thaharah terms, nisab — each variant must pass the
  corpus-attestation test or be replaced with an attested variant.

### `app/rag/translation.py`

- `TranslationError` — wraps googletrans/network failures with cause.
- `translate_batch(texts, dest, *, service_url="translate.googleapis.com") ->
  dict[str, str]` — one `asyncio.run` + one `async with Translator()` session +
  one bulk call; lazy `from googletrans import Translator`; `src="ar"`
  explicit.
- `GoogleTranslateTransformer(cache, dest)` — sync callable
  `(text, lang) -> (text, lang)`: `lang=="ar"` → `(cache[text], dest)`, miss →
  `TranslationError`; non-ar passthrough. Pure — no network on the hot path.

### `app/retrieval/balanced.py` (changes)

- New optional ctor arg `sparse_query_transformer: Callable[[str], str] | None`.
- `search()`: exact detection on the original query (unchanged) → all-paths
  transformer (unchanged) → `sparse_text = sparse_transformer(text) if set else
  text`; sparse pools search `sparse_text`, dense pools search `text`.
- Exact hits are deduped among themselves (same `source_id` twice → one rank-0
  hit) in addition to the existing exact-vs-pool dedupe.

### `scripts/evaluate_retrieval.py` (changes)

- New flags: `--lang-source {golden,detected}` (default `golden`),
  `--expansion {none,sparse}` (default `none`), `--ar-translate {none,id,en}`
  (default `none`).
- Guards: `--expansion sparse` with `--mode dense` → argparse `parser.error`
  → exit code 2 (expansion is sparse-only; prevents meaningless configs).
- One `ExactDetector` built per run, shared by retriever and probe eval.
- `--lang-source detected`: `detect_language(question)` decides routing;
  `detected_lang` recorded per question (column present in all W4 runs).
- Classifier output recorded per question (`intent`, `topic` columns).
- `--ar-translate {id,en}`: collect ar questions, `translate_batch` once, commit
  the cache JSON, wire `GoogleTranslateTransformer` as `query_transformer`;
  failure → exit 1 with cause.
- Console summary additionally prints per-language detection accuracy when
  `--lang-source detected`.

## Error handling

- Qdrant unreachable → clear message + exit 1 (unchanged).
- `--expansion sparse` + `--mode dense` → argparse `parser.error` → exit code 2.
- Translation failure (network, HTTP 5xx, banned IP, missing cache entry) →
  `TranslationError` → CLI exit 1 with cause; no silent fallback.
- Malformed `synonyms.json` / `topics.json` schema → loud `ValueError` naming
  the path and the problem.
- Unknown `language` values → loud `ValueError` (unchanged).

## Testing (TDD)

Fast suite (stubs + local Qdrant shim; no models, no server, no network):

- `test_query_analyzer.py` — §16.1 shape; ID/EN/AR keyword hits per topic;
  word-boundary no-false-positives; no-hit → `other`/null; source_preference
  mapping; loader schema guard.
- `test_terminology.py` — loader guard; expansion appends deduped variants;
  unmatched query unchanged; partial-boundary cases; every variant corpus-
  attested (offline registry streaming; case-insensitive Latin, substring
  Arabic).
- `test_translation.py` — non-ar passthrough; cache hit; miss →
  `TranslationError`; `translate_batch` with stubbed Translator (monkeypatched
  at the lazy-import point) incl. error mapping; no real network.
- `test_exact.py` — leading zeros (`QS 02:183` → `quran:2:183`); `Bukit 15`
  yields no match (ambiguous exclusion).
- `test_balanced.py` — exact self-dedupe; sparse-only transformer (expanded
  text reaches sparse, original reaches dense); default None = identity.
- `test_reference_queries.py` — new probe validated against the archive.
- `test_language.py` — extended Arabic script blocks detected as `ar`.
- `test_evaluate_cli.py` — flag validation (expansion×dense guard), slug
  composition, lang-source modes, detection-accuracy aggregation as pure
  functions.
- `pyproject.toml` — filterwarnings entry for the qdrant version-check warning;
  fast suite output pristine.

Slow suite (`RUN_SLOW=1`): real-index smoke extended with ≥1 ar and ≥1 en query
(dense_ar/dense_en exercised — "routing regressed" separable from "model
quality"). The translation experiment is verified via the eval CLI runs with
committed artifacts, not the automated suite (network-dependent by nature).

## Verification

1. `uv run pytest` — fast suite green, pristine output, no model downloads.
2. `RUN_SLOW=1 uv run pytest tests/test_retrieval_real.py` — green (server up).
3. Seven eval runs exit 0; CSVs + both translation-cache JSONs committed under
   `evaluation/results/`.
4. `git status --short source_truth/` empty — read-only contract held.
5. W4 checkboxes ticked in the 8-week plan; report committed to
   `docs/superpowers/reports/2026-09-03-week4-query-understanding-report.md`
   with the per-language comparison table, detection accuracy, the translation
   verdict vs the 0.000 ar baseline, and the guardrail check.

## Definition of Done (Week 4)

- [ ] `app/rag/query_analyzer.py`, `terminology.py`, `translation.py` in place with fast tests.
- [ ] `config/topics.json` + extended `config/synonyms.json` committed; every variant corpus-attested by test.
- [ ] Expansion wired sparse-only; dense path structurally untouched by expansions.
- [ ] Routing A/B measured (`dense-detected` run) with detection accuracy reported.
- [ ] 7-run A/B matrix executed; all CSVs committed; W3 baseline rows reproduced where expected.
- [ ] Arabic translation experiment run for ar→id and ar→en; caches committed; verdict recorded against the 0.000 direct-ar baseline.
- [ ] Task 0 carry-overs closed (leading zeros, alias warning + probe, exact self-dedupe, detector-once, ar/en smoke, pristine suite, structural minors).
- [ ] Guardrail upheld: default retriever stays dense unless beaten on graded nDCG@10.
- [ ] `source_truth/` untouched; no LLM-generated religious text; MT output query-side only.
