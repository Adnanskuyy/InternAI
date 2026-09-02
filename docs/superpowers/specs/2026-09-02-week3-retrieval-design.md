# Week 3 — Retrieval: Design

**Date:** 2026-09-02
**Status:** Approved (user reviewed in session; Approach A — per-path modules + balanced facade)
**Pedoman refs:** §§18–20, 27 (§29 W3); DoD §30
**8-week plan refs:** Tasks 3.1–3.5
**Week 2 report carry-overs consumed:** `k <= 0` guard in `recall_at_k`; `query: ` E5 prefix on the query side; in-memory Qdrant shim already in place from W2 (documented in `tests/conftest.py`).

## Goal

Deliver Week 3 of the v2 rebuild: exact reference detection (§18), BM25 sparse
retrieval, vector retrieval with per-language routing (the v1 F3 structural fix),
source-balanced candidate pools (§20), and the retrieval eval harness with the
first baseline run on the graded golden set (§27) — all TDD, followed by a report.

## Non-goals

- No RRF/weighted fusion, reranking, or Evidence Objects — Week 6.
- No query expansion, synonym dictionary, intent classifier, or full language
  detection — Week 4 (Tasks 4.1–4.5). The routing mechanism lands here; detection
  is intentionally minimal.
- No LLM query translation (AR→ID/EN) implementation. The mentor-directed Arabic
  experiment (translate the Arabic query to ID/EN, search, translate back) is
  *designed for* via a query-transformer hook, but its implementation and A/B run
  land in Week 4 or later. Answer-side back-translation is a Week 7 concern.
- No refusal/capability handling — Week 7 (§26). Empty-expected golden questions
  (Q26–Q30) are excluded from retrieval aggregates.
- No change to `source_truth/` (read-only, §3), the index schema, or the W2
  normalizer/indexer contracts.

## Key decisions

1. **Arabic strategy (mentor guidance, user-approved):** Week 3 measures Arabic
   queries *directly* against `dense_ar`/`sparse_ar` as the honest baseline;
   ID/EN performance is the priority. The per-language baseline rows give the
   comparison point for the later translation experiment.
2. **Baseline headline = routed + balanced dense.** `BalancedRetriever` defaults
   to `paths=("dense",)` — per-language dense routing plus §20 pools. This
   matches the global guardrail ("default retriever is dense until a
   rerank/fusion config beats it on graded nDCG@10"). BM25 and exact paths are
   measured and reported separately, so W4/W6 improvements have comparison
   points for every path.
3. **Per-path modules + balanced facade (Approach A).** `exact.py`, `dense.py`,
   `sparse.py` are single-pool retrievers (optional `source_filter`); `balanced.py`
   composes them into §20 pools. W6 fusion then composes the same paths without
   touching them. One concern per module; each independently testable with the
   W2 stubs + local-Qdrant shim.
4. **Per-language routing.** A query resolves to language `ar`/`id`/`en`, which
   selects the named vector pair (`dense_{lang}` / `sparse_{lang}`). Eval passes
   the golden set's explicit `language` field (deterministic runs); runtime
   detection is a minimal heuristic in `language.py` (Arabic script → `ar`;
   otherwise ID/EN stopword overlap, tie → `id`, the primary audience language).
   Full detection + routing wiring is W4 Task 4.4.
5. **E5 query prefix owned by the encoder (carry-over).** `STDense` gains
   `embed_queries` applying `query: ` (documents keep `passage: ` inside
   `embed`). `DenseEncoder` protocol gains `embed_queries`; the test stub mirrors
   it so fast tests exercise the same code path. Sparse needs no change:
   fastembed `Qdrant/bm25` emits TF-only query vectors and Qdrant applies the
   collection-side `Modifier.IDF` at query time.
6. **Exact detection is pure; validation is the retriever's job.** `ExactDetector`
   maps text → candidate `source_id`s (no server). `BalancedRetriever` resolves
   each candidate to its deterministic point id (W2 `uuid5`) and validates
   existence via `client.retrieve`; missing ids are silently dropped (the archive
   may not contain them — v1 decision kept). Exact hits are prepended with rank 0.
7. **Corpus-derived alias data, no hardcoded surah list.** `build_surah_aliases`
   (surah transliteration + translation + Arabic name → surah number) and
   `build_bukhari_primary` (`primary_reference` string → source_ids) stream the
   W1 adapters over `source_truth/`, same as the normalizer — deterministic,
   fixture-testable offline, and they grow automatically with the archive.
8. **Suffix safety (§18).** Numeric captures are `(\d+)([a-z]?)`; the suffix is
   part of the lookup key, so `"690b"` never matches `"690"`; bare `Bukhari`
   without a number is ignored rather than guessed.
9. **Exact-reference probes live in a dedicated file** (user decision;
   v1 finding F6): `evaluation/reference_queries.json`, ~10 probes covering §18
   patterns (numeric, surah-name ID/EN/AR, Bukhari with and without suffix) plus
   negative probes (`QS 2:999` → no match, bare `Bukhari` → ignored). A unit test
   validates every expected `source_id` against the archive (same pattern as
   `test_golden_set.py`).
10. **Query-transformer hook (W4-ready, no LLM in W3).** `BalancedRetriever`
    accepts `query_transformer: Callable[[str, str], tuple[str, str]] | None`
    (default identity), applied *after* exact detection and *before* dense/sparse
    search, receiving and returning `(text, lang)`. The W4 translation experiment
    plugs in here without re-architecture.
11. **Metrics completed (§27).** `evaluation/metrics.py` gains `mrr`,
    `hit_rate`, `precision_at_k`, `exact_reference_accuracy`, and the carry-over
    `k <= 0` guard on `recall_at_k`. nDCG@10 (graded) already exists.
12. **Eval I/O conventions (W2 CLI style).** Console output ASCII-only (avoids
    the Windows-codepage Arabic-garbling); CSV/report artifacts written UTF-8;
    Qdrant unreachable → clear message + exit 1; unknown `language` → loud
    `ValueError` (W2 guard style).

## Modules

```text
app/retrieval/
├── base.py        # RetrievalHit dataclass; QURAN_POOL=15, HADITH_POOL=20 (§20)
├── language.py    # detect_language(query) -> "ar"|"id"|"en" (minimal heuristic)
├── exact.py       # ExactMatch, ExactDetector, build_surah_aliases, build_bukhari_primary
├── dense.py       # DenseRetriever — vector path, per-language routing
├── sparse.py      # BM25Retriever — sparse path
└── balanced.py    # BalancedRetriever facade (§20), exact prepend, transformer hook
app/indexing/
└── embedding.py   # + STDense.embed_queries (QUERY_PREFIX "query: "), protocol gains embed_queries
evaluation/
├── metrics.py             # + mrr, hit_rate, precision_at_k, exact_reference_accuracy, k<=0 guard
└── reference_queries.json # ~10 exact-reference probes (+ corpus-validation test)
scripts/
└── evaluate_retrieval.py  # CLI: --mode {dense,sparse,dense+sparse}, per-language CSVs
tests/
└── test_exact.py, test_dense.py, test_sparse.py, test_balanced.py, test_language.py,
    test_metrics.py (extended), test_reference_queries.py, test_evaluate_cli.py
```

### `app/retrieval/base.py`

- `@dataclass RetrievalHit: source_id, score, rank, origin, payload` with
  `origin ∈ {"exact","dense","sparse"}`; `payload` is the point payload dict
  (at least `reference`, `source_name`, `source_type`) for eval listings.
- Exact hits use sentinel `score=1.0`; `origin` distinguishes them.

### `app/retrieval/exact.py` (§18)

- `@dataclass ExactMatch: source_id, matched_text, kind` with
  `kind ∈ {"quran_numeric","quran_surah_name","bukhari_primary"}`.
- `ExactDetector(surah_aliases, bukhari_primary).detect(query) -> list[ExactMatch]`
  — patterns: `QS 2:183` / `QS. 2:183` / `QS 2 ayat 183` / `Surah 2 ayat 183`;
  `Al-Baqarah 183` / `Surah Al-Baqarah ayat 183` (alias map, name normalization:
  lowercase, hyphens/spaces collapsed — matches transliteration, translation, and
  Arabic name); `HR Bukhari 5` / `Bukhari 5` / `Hadis Bukhari 5` (primary-reference
  lookup). Returns matches in detection order; ambiguous input (no number) yields
  no match.
- `build_surah_aliases(resolved)` → `dict[str, int]`; `build_bukhari_primary(resolved)`
  → `dict[str, list[str]]`; both stream adapters over the read-only corpus (W1
  registry pattern), cached by the caller for the process lifetime.

### `app/retrieval/language.py`

- `detect_language(text) -> str`: any `[\u0600-\u06FF]` char → `"ar"`; else
  stopword-overlap scoring (small ID and EN stopword sets) → higher wins; tie or
  no signal → `"id"` (documented default). Raises `ValueError` on non-string input.

### `app/retrieval/dense.py` / `sparse.py`

- `DenseRetriever(client, collection, dense: DenseEncoder)` —
  `search(query, *, lang, source_filter=None, limit)`: `dense.embed_queries([query])`
  → `client.query_points(collection, using=f"dense_{lang}", query=vec, limit,
  query_filter=source_filter, with_payload=True)` → `list[RetrievalHit]`
  (`origin="dense"`).
- `BM25Retriever(client, collection, sparse: SparseEncoder)` — identical shape,
  `sparse.encode([query])`, `using=f"sparse_{lang}"` (`origin="sparse"`).
- Both raise `ValueError` for `lang ∉ {"ar","id","en"}` (loud guard).

### `app/retrieval/balanced.py` (§20 + §18 ordering)

- `BalancedRetriever(client, collection, dense, sparse, exact=None, *,
  paths=("dense",), quran_pool=QURAN_POOL, hadith_pool=HADITH_POOL,
  query_transformer=None)`.
- `search(query, *, lang=None, top_k=10) -> list[RetrievalHit]`:
  1. `lang = lang or detect_language(query)`.
  2. Exact: `exact.detect(query)` on the *original* text (references are
     language-agnostic; translation must not run before detection) → resolve
     `point_id(source_id)` → `client.retrieve` → prepend rank-0 hits.
  3. `text, lang = query_transformer(query, lang)` if set, else identity.
  4. Per enabled path: two filtered queries — `source_type == "quran"` limit
     `quran_pool`, `source_type == "hadith"` limit `hadith_pool` (merged Quran
     id/en points are covered by the single `quran` filter; `sources` index stays
     available for W4+ multi-source filtering).
  5. Merge: dense pools (same encoder, comparable scores) sorted by score desc;
     if `paths=("dense","sparse")` (A/B-only config), merge by alternating path
     ranks with dedupe — BM25 and cosine scores are not cross-comparable, RRF
     lands in W6.
  6. Dedupe by `source_id` (first occurrence wins), exact hits always first,
     trim to `top_k`, assign final ranks 0-based.

### `scripts/evaluate_retrieval.py`

- Args: `--mode {dense,sparse,dense+sparse}` (default `dense`), `--collection`
  (default `islamic-sources-v2`), `--url` / `QDRANT_URL`, `--top-k 10`,
  `--out-dir evaluation/results`.
- Loads `evaluation/questions.json`; routes with each question's explicit
  `language` field; **excludes** empty-expected questions (Q26–Q30) from
  aggregates, listing them separately as no-answer questions (Q26–Q28 refusal,
  Q29–Q30 out-of-scope — all deferred to the W7 refusal/capability eval, §26).
- Per-language aggregate rows: recall@5, recall@10, MRR@10, nDCG@10, hit
  rate@10, precision@5 — languages `id`/`en`/`ar`, with `ar` measured direct
  (baseline for the W4 translation experiment).
- Reference probes: runs `evaluation/reference_queries.json` through
  `ExactDetector` + validation; reports exact-reference accuracy (detection-only
  and index-validated).
- Outputs: `YYYY-MM-DD-w3-baseline-summary.csv`, `…-per-question.csv`,
  `…-exact-ref.csv` (UTF-8); ASCII-only console summary; importable `main()` for
  tests (W2 CLI pattern with sys.path bootstrap).

## Error handling

- Qdrant unreachable → clear message + exit 1 (W2 CLI style).
- Unknown `language` value (questions.json or API caller) → loud `ValueError`.
- Exact candidates absent from the index → silently dropped (not an error).
- Points lacking a vector for the routed language → simply not returned by
  Qdrant; no special casing.
- Model load failure → message naming the model + offline note (existing
  encoders' lazy-load behavior is reused).

## Testing (TDD)

Fast suite (stubs + local Qdrant shim; no models, no server):

- `test_exact.py` — every §18 pattern (`QS 2:183`, `QS. 2:183`, `QS 2 ayat 183`,
  `Surah 2 ayat 183`, `Al-Baqarah 183`, `Surah Al-Baqarah ayat 183`, Arabic-name
  probe, `HR Bukhari 5`, `Bukhari 1`, `Hadis Bukhari 5`), alias map built from
  fixture payloads, suffix safety (`690b` never matches `690`), bare `Bukhari`
  ignored, wrong refs yield no candidate.
- `test_dense.py` / `test_sparse.py` — correct named vector queried per language
  (assert via fake/local client), `source_filter` respected, query-side `query: `
  prefix applied (`test_embedding.py` extension), loud language guard.
- `test_balanced.py` — pools fetched with limits 15/20 (fake client records
  calls), exact hits prepended and validated via `client.retrieve`, dedupe by
  `source_id`, trim to top_k, final ranks, default `paths=("dense",)`, dense+sparse
  alternation, transformer hook applied after exact detection.
- `test_language.py` — ar/id/en cases, tie → `id`.
- `test_metrics.py` — new metrics incl. edge cases; `recall_at_k` k≤0 regression.
- `test_reference_queries.py` — probe schema + every expected `source_id` exists
  in the archive (mirror `test_golden_set.py` corpus validation).
- `test_evaluate_cli.py` — `--help`, mode validation, empty-expected exclusion
  (aggregation logic as pure functions; no server).

Slow suite (`RUN_SLOW=1`): real-index smoke against `islamic-sources-v2` — a few
golden questions per language return non-empty hits; an Indonesian query returns
`dense_id`-routed results.

## Verification

1. `uv run pytest` — fast suite green, no model downloads.
2. `RUN_SLOW=1 uv run pytest` — real-index smoke green (server up).
3. `uv run python scripts/evaluate_retrieval.py` — exit 0; three CSVs committed
   under `evaluation/results/`; per-language baseline table in the W3 report.
4. `git status --short source_truth/` empty — read-only contract held.
5. W3 checkboxes ticked in the 8-week plan; report committed to
   `docs/superpowers/reports/2026-09-02-week3-retrieval-report.md`.

## Definition of Done (Week 3)

- [ ] `exact.py`, `dense.py`, `sparse.py`, `balanced.py`, `language.py`, `base.py` in place with fast tests.
- [ ] `query: ` query-side prefix implemented; `recall_at_k` k≤0 guard landed.
- [ ] §27 metrics complete: recall@5/@10, MRR, nDCG@10, hit rate, precision@k, exact-reference accuracy.
- [ ] `evaluation/reference_queries.json` committed and corpus-validated.
- [ ] Baseline run executed against the real index; per-language rows (id/en/ar-direct) in committed CSVs.
- [ ] W3 report + plan checkboxes; `source_truth/` untouched; no LLM-generated religious text anywhere.
