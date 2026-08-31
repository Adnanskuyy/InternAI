# Week 2 Report — Normalization & Index

- **Date:** 2026-08-31
- **Branch:** `v2-rebuild`
- **Spec:** [docs/superpowers/specs/2026-08-31-week2-normalization-index-design.md](../specs/2026-08-31-week2-normalization-index-design.md)
- **Plan:** [docs/superpowers/plans/2026-08-31-week2-normalization-index.md](../plans/2026-08-31-week2-normalization-index.md)

Pedoman §29 Week 2 (Normalization & Index) is complete. All tasks (2.0-2.6) were executed subagent-driven with per-task code review, one fix wave where the slow suite caught a real incompatibility (dense encoder), and a full verification pass against the real corpus and Qdrant server (Task 2.6). This report summarizes what was done, results, findings, decisions, and what comes next.

## What we did

Scope: Week 1 carry-over guards, the normalizer (IndexedDocument + §11 templates + per-language fields + Quran id/en merge), embedding protocols with dense/sparse implementations and fast test stubs, the Qdrant indexer (6 named vectors, UUID5 ids, payload indexes, idempotent rebuild), the build CLI with validation gates, and the slow verification suite against the real corpus. 8 commits on `v2-rebuild`:

```
3cbb40c fix(w2): loud Quran language guard + Bukhari extra-file gate + base.py branch tests
b0fcc75 feat(w2): normalizer with §11 search_text, per-language fields, Quran id/en merge
a7d3497 feat(w2): embedding protocols + fastembed dense/BM25 impls, pin fastembed 0.8.0
9a922c1 feat(w2): Qdrant indexer with per-language named vectors and idempotent rebuild
0732fc9 feat(w2): build_index CLI with validation gate and count verification
c3ff2dc test(w2): slow verification for real corpus build
716a0d3 docs(w2): dense encoder swap to sentence-transformers (fastembed lacks e5-base)
bbc5100 fix(w2): dense encoder via sentence-transformers (fastembed lacks e5-base)
```

Components delivered:

- **`app/indexing/normalizer.py`** — `IndexedDocument` (14 spec fields; `source_type` Literal; `raw_locator` dict or list); `compose_search_text` per §11 templates (Quran and Bukhari/kitab variants, clean-reference fallback); `normalize_sources` streams hadith/kitab passthrough and buffers Quran docs by `source_id`, flushing one merged doc per ayat (counterpart fills only `None` fields, `raw_locator` becomes a two-entry list, `languages` metadata added). Carry-over fixes first (commit 3cbb40c): loud `ValueError` on unknown Quran language, Bukhari extra-file gate, two `base.py` branch tests.
- **`app/indexing/embedding.py`** — `DenseEncoder`/`SparseEncoder` Protocols; `STDense` (sentence-transformers, exact model `intfloat/multilingual-e5-base`, `dim = 768`, explicit `passage: ` prefix, `normalize_embeddings=True`, lazy model load); `FastembedBM25` (`Qdrant/bm25`, converts to `qdrant_client.models.SparseVector`); `DENSE_MODEL`/`SPARSE_MODEL` constants. `tests/stubs.py` — sha256-deterministic `StubDense` (8-dim) and `StubSparse` so fast tests never download models or need a server.
- **`app/indexing/indexer.py`** — `point_id = uuid5(NAMESPACE_URL, "islamic-rag:{source_id}")` (deterministic, idempotent rebuilds); `ensure_collection` creates named vectors `dense_ar/id/en` (COSINE, 768) + `sparse_ar/id/en` (Modifier.IDF) and ensures KEYWORD payload indexes on `source_type` and `sources`; `index_documents` upserts in 256-doc batches, calling each encoder exactly once per language per batch; docs with an empty `search_{lang}` get no vector for that language; `validate_index` exact-count check.
- **`scripts/build_index.py`** — sys.path bootstrap; `run_audit` gate runs before any indexing; `BuildError` on audit failure or logical/physical count mismatch; `--url`/`QDRANT_URL`, `--collection` (`islamic-sources-v2`), `--batch-size`, `--no-recreate`; ASCII-only output, rc 0/1.
- **`tests/test_build_real.py`** — slow verification: real normalize counts, encoder smoke (768-dim dense + BM25 sparse), and a full build against the real server; gated behind `RUN_SLOW=1`.

## Results

All verification steps pass (Task 2.6, post-fix):

- **Fast suite:** `uv run pytest -v` -> 59 passed, 8 skipped (slow-gated), no model downloads, no server needed.
- **Slow normalize:** 13,513 docs, 13,513 unique `source_id`s; 6,236 Quran ayat each carrying both Indonesian and English translations.
- **Encoder smoke:** `STDense` loads `intfloat/multilingual-e5-base` (768-dim) and encodes; `FastembedBM25` sparse encoding OK.
- **CLI end-to-end build:** `uv run python scripts/build_index.py` -> exit 0 in ~398 s:

  ```
  [quran_id] OK docs=6236 errors=0
  [quran_en] OK docs=6236 errors=0
  [bukhari] OK docs=7277 files=97 errors=0
  [build] collection=islamic-sources-v2 points=13513 dense_ar=13513 dense_id=13513 dense_en=13513 sparse_ar=13513 sparse_id=13513 sparse_en=13513
  ```

  All six vector counts equal the point count: 13,513 points, one per unique `source_id`.
- **Build pytest (recreate=True rebuild):** `tests/test_build_real.py::test_real_build_to_server` passed in ~395 s.
- **Idempotency:** a second CLI run exited 0 with byte-identical audit and summary lines.
- **Server-side confirmation:** `islamic-sources-v2` `points_count=13513`; dense vectors 768-dim, Cosine. Pre-existing collections (`islamic-sources`, `islamic-sources-e5-small`, `scratch-named-vec`) untouched.
- **Raw-source integrity:** `git status --short source_truth/` empty — corpus untouched; the read-only contract held.

## Findings

1. **fastembed 0.8.0 cannot load `intfloat/multilingual-e5-base`.** Its `TextEmbedding` registry has no E5-base — the only E5 dense model is `intfloat/multilingual-e5-large` (1024-dim) — so the slow encoder smoke failed with `ValueError: Model intfloat/multilingual-e5-base is not supported in TextEmbedding`. Fast tests never caught it because they use stubs by design. User-approved fix (spec change record 4): dense encoding implemented via sentence-transformers keeping the exact model and dim; fastembed stays only for BM25 sparse, still pinned `==0.8.0`. Consequence: **E5 prefixes are now owned by our code** — `passage: ` is applied to documents inside `STDense.embed`, and the `query: ` prefix for queries is Week 3's responsibility.
2. **qdrant-client local mode no-ops `create_payload_index` and hardcodes `payload_schema={}`** (verified against installed 1.19.0), so the brief's schema assertion cannot pass against `QdrantClient(":memory:")` on any version. The fast tests carry a test-only conftest shim that patches `QdrantLocal` to record requested payload indexes; remote clients and all production code are untouched, and behavior against a real server is unaffected (confirmed by the real build).
3. **W1's `run_audit` hard-merges default corpus gates** (114/6236, 97/7277) for every source, so a config without `expected` keys never passes on fixtures. Fixture-based CLI tests must therefore supply fixture-appropriate `expected` gates (`scripts/validate_sources.py` left untouched per its do-not-modify marker).
4. **Real build timing:** ~6-7 minutes per full build on GPU (398 s first run, 338 s rerun, roughly 2k points/min; torch cu128) — faster than earlier CPU-based estimates. First real `STDense` use downloads ~1.1 GB of E5-base weights from HuggingFace (expected, slow-gated).
5. **Review-loop catches:** `stats.points` was never incremented in the first indexer iteration (GREEN iteration 1 exposed it); the reviewer's Critical against Task 2.6 (ImportError at HEAD) was adjudicated a stale-diff-range artifact — the fix commit landed after the review range ended, and HEAD was verified importing `STDense` cleanly with all tests collecting.
6. **Idempotency held end-to-end:** UUID5 point ids plus recreate semantics produced a byte-identical second CLI run — rebuilds are safe to repeat.

## Decisions

- **Schema A:** Quran id/en documents are merged by `source_id` into one point carrying both translations — 13,513 points total (6,236 merged ayat + 7,277 Bukhari), one point per unique `source_id`.
- **Per-language named vectors:** `dense_ar`/`dense_id`/`dense_en` (768, Cosine) + `sparse_ar`/`sparse_id`/`sparse_en` (IDF), prepared now so Week 3 routing targets the right field.
- **UUID5 deterministic point ids** (`islamic-rag:{source_id}` namespace) — idempotent, repeatable rebuilds.
- **Payload indexes on `source_type` and `sources` (KEYWORD)** — in place for Week 3 source balancing (quran top_k 15 / bukhari top_k 20) and multi-source filtering.
- **fastembed pin `==0.8.0` for sparse only; dense via sentence-transformers** (`STDense`, exact model `intfloat/multilingual-e5-base`, dim 768) — spec change record 4.

## Next: Week 3

- **Exact reference detection** (§18) — `QS 2:183`, `Al-Baqarah 183`, `HR Bukhari 5`, suffix-safe.
- **BM25 (sparse) retrieval** over the `sparse_*` named vectors; **vector (dense) retrieval with per-language routing** — the `dense_id`/`dense_en`/`dense_ar` named vectors are ready; apply the `query: ` E5 prefix on the query side (our code owns prefixes now).
- **Source balancing** (§20) on the `source_type`/`sources` payload indexes — quran top_k 15 / bukhari top_k 20.
- **Retrieval eval harness + baseline run** on the graded golden set (recall@5/@10, MRR, nDCG@10, hit rate, precision@k, exact-reference accuracy per §27); baseline first, then optimize.

### Carry-overs (deferred minors from the review loop, see ledger)

Deferred minors are tracked in the SDD ledger and carried forward; the ones relevant to Week 3:

- **Week 3 (from the Week 1 report):** add a `k <= 0` guard to `recall_at_k` (negative k slices from the tail) before the eval harness consumes it.
- Apply the `query: ` prefix on the dense query path in Week 3's retriever (documents already get `passage: `).
- Double `run_audit` per CLI run (audit lines print twice — cosmetic; dedupe when the CLI is next touched).
- Document the conftest local-mode patch in-file (2-3 line comment) when `tests/conftest.py` is next touched.
- `DenseEncoder`/`SparseEncoder` are not `@runtime_checkable` — add it if `isinstance` checks are ever needed.
- `search_text` can render `None` for hypothetically one-language docs (audit-only field, never embedded; real corpus verified complete).
- The CLI connection-failure test cannot pin which failure branch fired (safe today; revisit if `main`'s error handling changes).
- Cosmetic build-log noise: `HF_TOKEN` unauthenticated-download warning.
