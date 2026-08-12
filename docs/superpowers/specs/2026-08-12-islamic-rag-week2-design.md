# Week 2 Design: Normalization & Index (Qdrant)

Date: 2026-08-12
Status: Approved (design), awaiting implementation plan

## Context

Week 1 delivered the raw source audit, `NormalizedDocument` model, and adapters
(`QuranAdapter`, `BukhariAdapter`) that validate `source_truth/` and stream
normalized documents. Per pedoman §3, the next stage is:

```
raw -> Raw Adapter -> NormalizedDocument -> Search Index / Qdrant
```

Week 2 builds the indexing layer: embedding, indexer, and the Qdrant collection
that Week 3 retrieval (exact + BM25 + vector hybrid) will query.

## Decisions

| Topic | Decision | Rationale |
|---|---|---|
| Vector DB | Qdrant (Docker, self-host) | Pedoman-aligned; payload filters support §20 per-source retrieval |
| Embedding model | `intfloat/multilingual-e5-base` (local, sentence-transformers) | Multilingual AR/ID/EN; 768-dim; free; offline |
| Collection layout | ONE collection `islamic-sources` + `source_type` payload filter | §20 needs per-source `top_k` (quran 15, bukhari 20) — two filtered queries on one collection beat two collections; single source of truth for stats |
| Point IDs | deterministic UUID5 of `{source_key}:{source_id}` (e.g. uuid5 of `quran_id:quran:2:183`, `bukhari:bukhari:book-10:row-85`) | **Collision catch:** §6 `source_id` is identical for quran_id and quran_en (`quran:2:183` from both files). UUID5 input = registry `id` (source_key) + `:` + §6 source_id is unique across all sources; the payload still carries the §6-compliant `source_id` + `source_key` + `raw_locator.file` for citation/evidence. Qdrant >=1.13 rejects non-UUID string point ids, so the plan's original string format is replaced (user-approved 2026-08-12) |
| Persistence | `data/processed/*.jsonl` optional `--dump` flag only | Normalized docs already stream; dump aids audit/evaluation, disabled by default (YAGNI) |
| Docker | `docker-compose.yml` in repo root | One command brings up Qdrant with volume |

## Architecture

### Docker Compose (`docker-compose.yml`)

- Service `qdrant`: image `qdrant/qdrant:latest`, ports `6333:6333` (REST), `6334:6334` (gRPC), volume `qdrant_storage:/qdrant/storage`.
- `config/qdrant.json` holds client config:

```json
{
  "url": "http://localhost:6333",
  "collection": "islamic-sources",
  "vector_size": 768,
  "distance": "Cosine",
  "embedding_model": "intfloat/multilingual-e5-base"
}
```

### `app/indexing/embedding.py` — Embedder

- `Embedder` Protocol: `encode(texts: list[str], *, batch_size: int = 32) -> list[list[float]]`; `is_ready() -> bool`.
- `MultilingualE5Embedder`: loads `intfloat/multilingual-e5-base` lazily via
  sentence-transformers `SentenceTransformer`; device auto (cuda/mps/cpu);
  batched encode with `normalize_embeddings=True` (cosine).
- **E5 prefixing is mandatory (accuracy-critical):** passages embedded with
  prefix `passage: `, queries (Week 3) with `query: `. Implemented as
  `passage_prefix(text)` / `query_prefix(text)` helpers so Week 3 reuses them.
- `FakeEmbedder` (test double): deterministic hash-based vectors of configured
  dim for unit tests, no model download.

### `app/indexing/normalizer.py` — Payload builder

- `build_payload(doc: NormalizedDocument, raw_locator: dict) -> dict`:
  validates `search_text` non-empty, returns the exact payload dict of the
  payload contract below (fields copied from `doc`, `raw_locator` merged).
- Keeps §11 search_text construction in adapters (Week 1), payload assembly in
  one place; unit-testable without Qdrant.

### `app/indexing/indexer.py` — Indexer

- `build_index(cfg, embedder, *, rebuild: bool, progress=None) -> IndexStats`:
  1. Read `config/sources.json`; for each enabled source resolve path /
     `path_glob` (glob sorted) under `source_truth/`.
  2. For each source, run adapter `validate_raw` (fail loudly), then
     `iter_documents`.
  3. Build `raw_locator` per §21 from the registry entry + source_id:
     - quran: `{"file": <filename>, "surah_id": s, "verse_id": v}`
     - bukhari: `{"file": "bukhari_N.json", "row_no": r}`
  4. Embed `search_text` in batches (`passage:` prefix).
  5. Upsert point: id = `make_point_id(source_key, doc.source_id)` (deterministic
     UUID5 — Qdrant >=1.13 rejects non-UUID string ids), vector = embedding,
     payload = full normalized fields + `raw_locator` (see payload contract).
     `source_key` = registry entry `id` (disambiguates quran_id vs quran_en).
  6. If `rebuild` (or collection missing), recreate collection first:
     `vector_size` from config, distance Cosine, `hnsw_config` default.
  7. Ensure payload index on `source_type` (keyword) for filtered retrieval.
- Returns per-source counts + total; total must equal 6,236 (quran_id) +
  6,236 (quran_en) + 7,277 (bukhari) = **19,749**.
- Idempotent: upsert overwrites same `source_id`; `--rebuild` for clean slate.

### Payload contract (the retrieval contract for Week 3)

```json
{
  "source_key": "quran_id",
  "source_id": "quran:2:183",
  "source_type": "quran",
  "source_name": "Al-Quran",
  "reference": "QS. Al-Baqarah [2]:183",
  "arabic": "...",
  "indonesian": "...",
  "english": null,
  "search_text": "Al-Quran\n...",
  "metadata": { "surah_id": 2, "...": "..." },
  "raw_locator": { "file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183 }
}
```

### `scripts/build_index.py` — CLI

- `uv run python scripts/build_index.py [--rebuild] [--dump data/processed]`
- Prints per-source progress (batches), final stats, exits 0/1.
- `--dump` writes `data/processed/<source_id>.jsonl` (audit/eval, optional).

## Dependencies (pyproject)

- `qdrant-client` (Qdrant HTTP client)
- `sentence-transformers` (pulls `torch` CPU wheel; large first install)
- dev: nothing new (pytest exists)

## Tests

- `test_embedding.py`: `FakeEmbedder` dims/shape; e5 prefix helpers
  (`passage:`/`query:` added, text otherwise untouched); real model test
  marked `@pytest.mark.slow` (skipped unless `RUN_SLOW=1`) to avoid 1 GB
  download in every run.
- `test_indexer.py` (integration, real Qdrant): collection created with
  vector_size 768/cosine; upsert then `retrieve` round-trips payload fields
  (source_id, reference, raw_locator); per-source counts match 6,236/7,277;
  rebuild recreates collection; duplicate run is idempotent (same count).
  Skipped with `pytest.mark.skipif` when Qdrant unreachable.
- `scripts/build_index.py` smoke: `--help`, and a real run against `source_truth`
  with the slow model (manual/gated — not part of default `pytest` run).

## Risks

- **Collision handling:** quran_id and quran_en share §6 `source_id` values;
  point ids are deterministic UUID5 of `{source_key}:{source_id}` (Qdrant
  >=1.13 rejects non-UUID string point ids; deviation user-approved
  2026-08-12). `source_key` also indexed as keyword payload field for
  per-source filtering.
- **Docker Desktop daemon must be running** for Qdrant (currently stopped —
  start before implementation).
- Model download ~1.1 GB one-time; torch CPU ~2 GB. Local disk is fine.
- Rebuild with 19,749 embeddings on CPU: a few minutes; progress reporting
  mitigates.

## Definition of Done (Week 2)

- `docker compose up -d qdrant` works; health OK on `:6333`.
- `build_index.py --rebuild` completes: 19,749 points, counts 6,236/6,236/7,277.
- Payload round-trip verified by tests; `source_type`/`source_key` filter
  returns only the matching source (per-source counts 6,236/6,236/7,277).
- Point ids (UUID5 of `{source_key}:{source_id}`) unique across all 19,749
  points (quran_id vs quran_en verified).
- `pytest` green (fast tests always; Qdrant tests run when daemon up).
- Spec + plan committed; index build reproducible from clean state.
