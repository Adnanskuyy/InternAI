# Week 4 Design: Hybrid Retrieval (Exact + BM25 + Vector, RRF Fusion)

Date: 2026-08-14
Status: Approved (design sections presented and user-approved 2026-08-14)

## Context

Weeks 1–2 delivered the Qdrant index (19,749 points: 6,236 quran_id + 6,236
quran_en + 7,277 bukhari, `intfloat/multilingual-e5-base`, 768-dim cosine) and
Week 3 delivered the retrieval evaluation per the mentor's request: 25 golden
questions, per-question top-10 listings with source/reference/text/score, and a
dense-only e5-base baseline (recall@5 0.253, recall@10 0.273, MRR@5 0.261).

The pedoman's Week 3 deliverables (§18–20) were not fully built yet — Week 3
was consumed by the mentor's evaluation request. This design completes them:

- §18 Exact reference detection ("QS 2:183" → `quran:2:183`)
- §19 Hybrid retrieval: exact + BM25 + vector, fused via RRF
- §20 Source balancing: quran top_k=15, bukhari top_k=20, then fusion

Mentor constraint remains: no LLM-generated religious text — every result
comes from the JSON source truth.

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Architecture | Qdrant-native hybrid: one Query API call with two `Prefetch` branches (dense + sparse) fused server-side via RRF | No local merging of score scales; leverages Qdrant's native fusion; matches §19 |
| BM25 engine | fastembed BM25 tokenizer (`Qdrant/bm25`, `SparseTextEmbedding`), stored as Qdrant sparse vectors | No `rank_bm25` dependency; tokenization + IDF is CPU-cheap; dense vectors are NOT re-embedded (CPU-only machine) |
| Collection migration | Recreate collection with named vectors (`dense` + `sparse`); copy existing dense vectors via `scroll(with_vectors=True)` + re-upsert; add sparse via `update_vectors` | Qdrant cannot rename the existing unnamed vector; scrolling avoids re-encoding 19,749 e5-base vectors (hours on CPU) |
| Sparse doc text | Same `search_text` used for dense embedding (recomputed from adapters during migration via deterministic point ids) | Guarantees migrated points and fresh builds produce identical sparse vectors |
| Exact detection | Regex patterns → candidate `source_id`s → validated against the index via indexed payload filters → prepended with rank 0 | §18 examples; no hardcoded surah list — alias map built from corpus payloads |
| Surah alias map | Built lazily from quran payload metadata fields (Arabic name, transliteration, translation), cached | Corpus-driven, expands automatically when the archive grows |
| Source balancing | One prefetch for all quran docs (both languages, limit 15) + one for bukhari (limit 20), RRF-fused, top_k returned, deduped by `source_id` | §20; quran_id/quran_en share `source_id` — one hit counts once |
| Query expansion placement | `SynonymExpander` applied only on the sparse/BM25 branch | Week 3 A/B showed expansion degrades dense embedding; lexical BM25 is where variants pay off |
| Eval A/B | `--mode dense|hybrid|both` in `evaluate_retrieval.py`; `both` (default) produces the A/B table on the same 25 golden questions | Reuses existing golden set and metrics; produces the mentor artifact |
| File naming | Keep `retriever.py` (dense) as-is; new modules `exact.py`, `bm25.py`, `hybrid.py` | Pedoman §15 lists `vector.py`; `retriever.py` already fills that role and is consumed by eval CLI + tests — renaming is churn with no functional gain (noted deviation) |

## Architecture

### `app/retrieval/bm25.py` — sparse vector tokenizer

- `class BM25Tokenizer`:
  - `__init__(self, *, model_name: str = "Qdrant/bm25")` — wraps fastembed
    `SparseTextEmbedding`.
  - `encode_documents(self, texts: list[str]) -> list[SparseVector]` and
    `encode_queries(self, texts: list[str]) -> list[SparseVector]` — return
    `qdrant_client.models.SparseVector(indices, values)`.
- No GPU, no heavy compute — tokenization + IDF over ~19,749 docs.
- Model name pinned at implementation time against the installed fastembed
  version (new dependency in `pyproject.toml`).

### `app/retrieval/exact.py` — exact reference detection

- `@dataclass ExactMatch: source_id: str; matched_text: str; kind: str` where
  `kind ∈ {"quran_numeric", "quran_surah_name", "bukhari_book"}`.
- `class ExactDetector`:
  - `__init__(self, *, quran_payloads: Iterable[dict] | None = None)` — builds
    the surah alias map lazily from quran payload metadata (surah Arabic name,
    transliteration, translation; normalized lowercase, accents stripped).
  - `detect(self, query: str) -> list[ExactMatch]` — patterns per §18:
    - `QS 2:183`, `QS 2 ayat 183`, `Q.S. 2:183`, `Surah 2 ayat 183` →
      `quran:2:183` (surah number + verse number)
    - `Al-Baqarah 183`, `Al Baqarah ayat 183`, `Surah Al-Baqarah 183`,
      Arabic name + number → `quran:{n}:{verse}` via alias map
    - `Bukhari 1`, `HR Bukhari 1`, `Hadis Bukhari 1`, `Bukhari 10` → lookup by
      book number against bukhari `metadata.book_file_no`/reference payload
      (matches primary reference, then validates against raw reference — §18)
  - Suffix-safe: `690b`, `690 d` style suffixes are never parsed as numbers —
    anything after the digits is preserved as a string token and only full
    strings match; ambiguous matches (e.g. bare `Bukhari` with no number) are
    ignored rather than guessed.
  - Returns matches in detection order; each is validated against the index
    before use (see hybrid).

### `app/indexing/indexer.py` — named vectors + batch upsert

- `ensure_collection` creates the collection with named vectors:
  - `dense`: `VectorParams(size=768, distance=COSINE)`
  - `sparse`: `SparseVectorParams()`
  - payload indexes: `source_type`, `source_key`, `source_id`, `reference`
    (keyword) — the two new indexes make exact-match filters fast.
- `build(...)` now (a) encodes dense and sparse in batches (fixes the deferred
  per-doc embed/upsert), (b) upserts points with both named vectors, (c) uses
  the same `search_text` for both vectors.
- `scripts/migrate_collection.py` (one-time, idempotent via collection check):
  1. Scroll all existing points with `with_vectors=True, with_payload=True`.
  2. Delete + recreate collection with the named-vector schema.
  3. Batch upsert old points as `vector={"dense": <old vector>}` + payload.
  4. Iterate `source_truth` adapters (same as `Indexer.build`), compute sparse
     vectors from `search_text`, `update_vectors` by deterministic point id
     (`uuid5(source_key, source_id)`).
  5. Verify count == 19,749 and spot-check a point has both vectors.
  - No dense re-embedding anywhere in this script.

### `app/retrieval/hybrid.py` — hybrid retriever

- `class HybridRetriever`:
  - `__init__(self, client, *, collection, embedder, spec, sparse_encoder,
    expander: SynonymExpander | None = None)`
  - `search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]`:
    1. `ExactDetector.detect(query)` → for each match, resolve point id(s) via
       `make_point_id` for the relevant source keys (quran matches check
       `quran_id` + `quran_en`; bukhari checks `bukhari`) and `client.retrieve`
       to validate existence → prepend found hits with `rank=0` (they are the
       answer anchor per §18).
    2. Dense query vector: `passage_prefix(query)` (e5 query prefix), embedded.
    3. Sparse query vector: tokenized from `expander.expand(query)` if an
       expander is set, else the raw query.
    4. Single `client.query_points` with a top-level
       `query=models.FusionQuery(fusion=models.Fusion.RRF)` and four flat
       prefetches (Qdrant fuses all prefetches of a FusionQuery parent via RRF):
       - `dense` + filter `source_type ∈ {quran_id, quran_en}` + `limit=15`
       - `dense` + filter `source_type == bukhari` + `limit=20`
       - `sparse` + filter `source_type ∈ {quran_id, quran_en}` + `limit=15`
       - `sparse` + filter `source_type == bukhari` + `limit=20`
       This balances the two source pools per §20 (15 quran / 20 bukhari per
       vector) and lets RRF rank across all four pools.
    5. Merge fused result with exact hits; dedupe by `source_id` keeping the
       best-scoring entry; trim to `top_k`; assign final ranks (exact hits
       first with rank 0, then fused results from rank 1); return
       `list[RetrievalHit]` (same dataclass as `Retriever`).
- Dense-only mode for A/B remains the existing `Retriever.search` path.

### `scripts/evaluate_retrieval.py` — A/B mode flag

- New flag `--mode {dense,hybrid,both}` (default `both`).
- `both` runs the dense baseline and hybrid on the same questions, prints and
  writes the A/B table: recall@5, recall@10, MRR@5 per mode, plus the
  per-question listing (rank, score, source, reference, snippet) and CSV export
  as in Week 3.
- Exact-reference questions: the report also shows exact-detection hit rate
  (questions containing an explicit reference where rank-0 exact hits fired).

## Error handling

- Qdrant unreachable → clear error + exit 1 (existing style).
- fastembed model download failure → clear message with model name; offline
  fallback note.
- Exact match validated against index; a detected reference that is absent
  from the index is silently dropped (not an error — archive may not contain
  it).
- Migration script refuses to run if collection already has named vectors
  (idempotency check) unless `--force`.

## Testing

- `tests/test_bm25.py`: fake-tokenizer unit (indices/values conversion) + real
  smoke test (skip when Qdrant down / model not cached).
- `tests/test_exact.py`: all §18 patterns (numeric, surah-name ID/EN/AR,
  Bukhari book), suffix preservation (`690b`), ambiguous no-number cases
  ignored, alias map built from fake corpus payloads.
- `tests/test_hybrid.py`: mocked-client unit (prefetch structure, RRF fusion
  call, dedupe, exact prepend) + Qdrant-gated integration (skip when daemon
  down): upsert named-vector points, hybrid search returns ranked
  `RetrievalHit`s, dedupe by `source_id` works.
- `tests/test_indexer.py`: named-vector schema created; batch path produces
  both vectors (existing tests updated).
- CLI smoke: `--help` and `--mode` validation.
- `uv run pytest -m "not slow"` green.

## Risks

- fastembed is a new dependency; model download (~few MB) requires network.
- Migration touches the production collection — mitigated by idempotency check,
  count verification (19,749), and a spot-check of both vectors after run.
- RRF gains are not guaranteed on this golden set (near-duplicate narration
  clusters); the A/B table reports honestly either way — acceptance is the A/B
  artifact + exact-detection hit rate, not a forced metric improvement.
- CPU-only machine: migration is tokenization-bound (~10–20 min), no dense
  re-embedding.

## Definition of Done (Week 4)

- `exact.py`, `bm25.py`, `hybrid.py` in place with tests; indexer builds named
  vectors with batched embed+upsert.
- Migration executed: `islamic-sources` has `dense` + `sparse` vectors, 19,749
  points, both vectors verified.
- `evaluate_retrieval.py --mode both` produces the dense-vs-hybrid A/B table +
  per-question listings + CSV report; exact-detection hit rate shown.
- `pytest -m "not slow"` green.
- Week 4 report + retrospective committed under `docs/superpowers/reports/`.
- No LLM-generated religious text anywhere.
