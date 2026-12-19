# Week 2 — Normalization & Index: Design

**Date:** 2026-08-31
**Status:** Approved (user reviewed in session; schema decision A)
**Pedoman refs:** §§7, 11–12, 15 (§29 W2); DoD §30
**8-week plan refs:** Tasks 2.1–2.5
**Week 1 report carry-overs consumed:** quran id/en index namespace decision (this spec); `QuranAdapter` unknown-language guard; Bukhari extra-files check; `base.py` branch tests.

## Goal

Deliver Week 2 of the v2 rebuild: per-language search-text composition (§11 + v1 F3),
the normalizer that merges Quran id/en documents, the embedding client (E5 dense +
BM25 sparse via fastembed), the Qdrant indexer (6 named vectors), and the
`build_index.py` CLI — all TDD, followed by a report.

## Non-goals

- No retrieval (exact/BM25/vector search, fusion, routing) — Weeks 3–4.
- No query expansion, reranking, evidence objects, API, or Docker packaging.
- No change to `source_truth/` (read-only, §3) or to the W1 adapters' data contract
  (beyond the two carry-over guard fixes).

## Key decisions

1. **Index schema A — one point per unique `source_id`, merged Quran id/en.**
   The Quran `id` and `en` files share `source_id`s (`quran:2:183` in both). The
   normalizer merges them into one document per ayat carrying both translations
   (`indonesian` from `quran_id`, `english` from `quran_en`). Point count becomes
   **13,513** (6,236 + 7,277), not v1's 19,749. Benefits: no duplicate Arabic
   embeddings, no retrieval-side dedupe, evidence payload always complete for both
   answer languages, natural extension for kitab. Cost (accepted): the merged point's
   `raw_locator` is a **list of two dicts** (id file first); the 8-week plan's W2
   verification line is amended accordingly.
2. **Per-language search fields (v1 F3 structural fix).** The index stores 6 named
   vectors — `dense_ar`, `dense_id`, `dense_en` (768, cosine) and `sparse_ar`,
   `sparse_id`, `sparse_en` (BM25, IDF modifier) — embedded from the raw per-language
   text (`arabic` / `indonesian` / `english`) only. Names, references, and labels are
   deliberately excluded from the embedded fields so no language dilutes another.
   `NormalizedDocument.search_text` is still composed per §11 and stored in the
   payload (audit/display contract), but is never embedded in v2.
3. **Deterministic point IDs.** Qdrant IDs must be uint or UUID; we use
   `uuid5(NAMESPACE_URL, "islamic-rag:{source_id}")` so rebuilds are idempotent
   (upsert overwrites the same id) and `source_id` remains the single identity.
4. **Dense embedding via sentence-transformers; sparse via fastembed.** 
   *Change record (2026-08-31, user-approved):* fastembed 0.8.0's model registry
   does not include `intfloat/multilingual-e5-base` (only `multilingual-e5-large`,
   1024-dim — verified empirically), so the dense encoder is implemented with
   `sentence-transformers` (already a project dependency, GPU-capable) loading the
   plan's exact model `intfloat/multilingual-e5-base` (768-dim, v1-baseline
   comparable). E5 prefixes are applied explicitly: `passage: ` for documents in
   `STDense.embed`, `query: ` for queries in Week 3. Sparse stays fastembed
   `Qdrant/bm25` with server-side `Modifier.IDF`. `fastembed` remains pinned to
   `0.8.0`. Encoders sit behind `DenseEncoder`/`SparseEncoder` protocols; tests use
   deterministic stubs, so the fast suite never downloads models.
5. **Qdrant server (user-run), client-agnostic indexer.** The indexer takes any
   `QdrantClient`. The CLI defaults to `--url http://localhost:6333` (env
   `QDRANT_URL`); a fresh collection `islamic-sources-v2` is created. Old v1
   collections are never touched. Week 8's docker-compose only swaps the URL.
6. **Payload indexes for source balancing.** Payload fields `source_type` (keyword)
   and `sources` (keyword list of contributing registry source ids, e.g.
   `["quran_id","quran_en"]`) get payload indexes — Week 3's per-source candidate
   pools (§20: quran 15 / bukhari 20) filter on these.
7. **Chunking (§12) is trivially satisfied:** 1 ayat = 1 point, 1 hadith record =
   1 point; no char-splitting anywhere.
8. **Carry-over guards land first (Task 2.0):** `QuranAdapter` raises `ValueError`
   on a `language` outside `{"id","en"}` (config typos must fail loudly before
   `search_text` composition); `BukhariAdapter.validate_raw` errors when
   `len(files) != expected_files` (catches extra files); the two untested
   `app/adapters/base.py` branches get tests.

## Modules

```text
app/indexing/
├── normalizer.py        # IndexedDocument, normalize_sources() (§11 + F3 fields + quran merge)
├── embedding.py         # DenseEncoder/SparseEncoder protocols, STDense, FastembedBM25
└── indexer.py           # ensure_collection, index_documents, point_id, IndexStats
scripts/
└── build_index.py       # CLI: validate -> normalize -> embed -> upsert -> verify (importable)
tests/
├── stubs.py             # deterministic StubDense / StubSparse (no model downloads)
├── test_normalizer.py
├── test_embedding.py    # contract tests only; real-encode smoke is slow-marked
├── test_indexer.py      # :memory: Qdrant + stubs
├── test_build_cli.py    # :memory: Qdrant + stubs, fixture corpus
└── test_build_real.py   # @pytest.mark.slow: real corpus + real encoders + real server
```

## Data model

```python
class IndexedDocument(BaseModel):
    source_id: str                      # quran:{s}:{v} | bukhari:book-{b}:row-{r}
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None    # merged from quran_id
    english: Optional[str] = None       # merged from quran_en
    search_text: str                    # §11 template; payload/audit only, never embedded
    search_ar: str = ""                 # == arabic (embedded -> dense_ar/sparse_ar)
    search_id: str = ""                 # == indonesian or "" (embedded -> dense_id/sparse_id)
    search_en: str = ""                 # == english or "" (embedded -> dense_en/sparse_en)
    sources: list[str]                  # contributing registry ids, e.g. ["quran_id","quran_en"]
    raw_locator: dict | list[dict]      # dict for Bukhari; [id-file, en-file] for merged Quran
    metadata: dict                      # merged; `languages` list replaces per-file `language`
```

### §11 search_text templates (payload only)

Quran (merged doc):
```
Al-Quran QS. Al-Baqarah[2]:183
Surah: Al-Baqarah
Arabic: {arabic}
Indonesian: {indonesian}
English: {english}
```
Bukhari (`clean_reference` = `Sahih al-Bukhari {primary_reference}`, e.g. `690b`;
falls back to the raw reference if parsing ever failed):
```
Sahih al-Bukhari 690b
Arabic: {arabic}
Indonesian: {indonesian}
English: {english}
```

### Quran merge rules

- Iterate registry sources in config order; buffer Quran docs by `source_id`.
- Merge counterpart fields: `indonesian` from the `id`-language doc, `english` from
  the `en`-language doc (first non-None wins; conflicts keep the first — impossible
  on the validated corpus). `reference`/`arabic`/surah metadata are identical across
  files; the id-doc values are the base.
- `metadata["languages"] = sorted list` (e.g. `["en","id"]`); the per-file
  `metadata["language"]` key is dropped on merged docs.
- `raw_locator = [id_doc.raw_locator, en_doc.raw_locator]`.
- A doc missing its counterpart is still yielded (with whatever translations exist) —
  the corpus gates make this observable, and the CLI's count checks catch it.

## Qdrant schema

```python
vectors_config = {
    "dense_ar": VectorParams(size=dense_dim, distance=Distance.COSINE),   # 768 in prod
    "dense_id": VectorParams(size=dense_dim, distance=Distance.COSINE),
    "dense_en": VectorParams(size=dense_dim, distance=Distance.COSINE),
}
sparse_vectors_config = {
    "sparse_ar": SparseVectorParams(modifier=Modifier.IDF),
    "sparse_id": SparseVectorParams(modifier=Modifier.IDF),
    "sparse_en": SparseVectorParams(modifier=Modifier.IDF),
}
```

- `ensure_collection(client, name, dense_dim, recreate=True)` — recreate drops and
  recreates (deterministic rebuild); `recreate=False` upserts over existing points.
- `index_documents(...)` embeds per batch per language, skipping empty fields, and
  writes only the vectors present for each point; returns `IndexStats` (point count +
  per-vector counts) used by the CLI's verification.
- Payload per point: `source_id, source_type, source_name, reference, arabic,
  indonesian, english, search_text, sources, raw_locator, metadata`.

## CLI

`scripts/build_index.py` (importable `build_index(...)` + `main(argv)`):

```
uv run python scripts/build_index.py \
  [--url http://localhost:6333] [--collection islamic-sources-v2] \
  [--source-root source_truth] [--config config/sources.json] \
  [--batch-size 256] [--no-recreate]
```

Flow: `run_audit` (reused from `scripts/validate_sources.py`) must pass → normalize →
index → verify (`points == docs`, print per-vector counts) → exit 0/1. ASCII-only
output; never prints Arabic. Tests inject a `QdrantClient(":memory:")` + stub
encoders; `main` constructs the real client from `--url`.

## Testing strategy (TDD)

- Fast suite: fixture mini-corpus (3 merged ayat + 3 hadith incl. `690b`) into
  `:memory:` Qdrant with deterministic stub encoders — merge logic, §11 templates,
  schema (6 named vectors incl. sparse + IDF), UUID5 id determinism, idempotent
  double-build, payload roundtrip, payload indexes, CLI gates (abort before indexing
  when validation fails).
- Slow suite (`RUN_SLOW=1`, requires the user's Qdrant server): real-corpus
  normalize counts (6,236 merged + 7,277 = 13,513, unique ids), fastembed encode
  smoke (768-dim dense, sparse indices/values), full build against
  `http://localhost:6333` with point + vector count gates and payload spot-checks
  (`quran:2:183` has both translations + 2-entry `raw_locator`).

## Verification

- `uv run pytest` green (fast, no downloads, no server needed).
- `RUN_SLOW=1 uv run pytest -m slow` green (server up).
- `uv run python scripts/build_index.py` exit 0: `points=13513`, every named-vector
  count `=13513` on the real corpus.
- `git status --short source_truth/` empty.

## Close-out

- Report: `docs/superpowers/reports/2026-08-31-week2-normalization-index.md`.
- Tick W2 checkboxes in `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md`
  (amended verification line included).
