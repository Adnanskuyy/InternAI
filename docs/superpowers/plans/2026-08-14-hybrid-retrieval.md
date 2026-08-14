# Hybrid Retrieval (Exact + BM25 + Vector, RRF) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete pedoman §18–20: exact reference detection, BM25 sparse vectors in Qdrant, and RRF-fused hybrid retrieval with source balancing (quran 15 / bukhari 20), plus a dense-vs-hybrid A/B evaluation on the 25 golden questions.

**Architecture:** Qdrant-native hybrid. The collection gains named vectors (`dense` = existing e5-base, `sparse` = fastembed BM25). `HybridRetriever.search` validates exact references first (rank-0 hits), then one `query_points` call with four `Prefetch` branches (dense/sparse × quran/hadith) fused by `FusionQuery(fusion=Fusion.RRF)`. Existing `Retriever` stays the dense-only path for A/B.

**Tech Stack:** Python 3.12, uv, qdrant-client 1.19 (installed; `models.Prefetch`, `models.FusionQuery`, `models.Fusion.RRF`, `models.SparseVector`, `models.SparseVectorParams`, `models.PointVectors` verified present), fastembed>=0.6 (new, `SparseTextEmbedding("Qdrant/bm25")`), pytest.

## Global Constraints

- Python >=3.12, uv-managed env. Add dependency with `uv add "fastembed>=0.6"` (updates pyproject.toml + uv.lock; commit both together).
- Fast suite: `uv run pytest -m "not slow"` from repo root. Qdrant-gated tests use the existing `_qdrant_or_skip()` pattern (skip when `http://localhost:6333` unreachable). Qdrant Docker must run for Tasks 2–3 integration tests and Task 8.
- No LLM calls anywhere. All displayed text comes from Qdrant payloads (source truth).
- Windows console can't print Arabic → in PowerShell run Arabic-printing commands as `$env:PYTHONIOENCODING="utf-8"; <command>`.
- Commit after each task, repo style (`feat:`, `test:`, `docs:` lowercase).
- Payload facts (verified in code): payload contains `search_text`; quran metadata keys `surah_id`, `surah_name_ar`, `surah_name`, `surah_translation`; bukhari metadata keys `primary_reference` (serialized as JSON ARRAY of regex group strings, e.g. `["5"]`), `raw_reference`, `clean_reference`; `source_type` values are `"quran"` (both quran_id/quran_en docs) and `"hadith"` (bukhari).
- The 25 golden questions contain NO explicit references — exact detection is validated by unit tests + a smoke section in the eval report, not by golden-question metrics.
- Task order is fixed; each task's `Produces` signatures are consumed verbatim by later tasks.

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `app/retrieval/bm25.py` | Create | `BM25Tokenizer` — lazy fastembed `SparseTextEmbedding` wrapper → `models.SparseVector` |
| `app/retrieval/exact.py` | Create | `ExactMatch`, `ExactDetector`, `build_surah_alias_map`, `normalize_alias` — §18 reference detection |
| `app/retrieval/retriever.py` | Modify | Extract `hit_from_payload()`; add `using="dense"` (named-vector collection requires it) |
| `app/retrieval/hybrid.py` | Create | `HybridRetriever` — exact validation + 4-prefetch RRF + dedupe → `list[RetrievalHit]` |
| `app/indexing/indexer.py` | Modify | Named-vector schema (`dense`+`sparse`), extra payload indexes, batched embed+upsert, `sparse_encoder` kwarg |
| `scripts/migrate_collection.py` | Create | One-time migration: scroll old vectors → recreate named schema → re-upsert dense → `update_vectors` sparse |
| `scripts/build_index.py` | Modify | Pass `BM25Tokenizer` so fresh production builds include sparse vectors |
| `scripts/evaluate_retrieval.py` | Modify | `--mode dense|hybrid|both`, hybrid run, A/B summary table + CSV, exact-reference smoke section |
| `tests/test_bm25.py` | Create | Unit (stubbed model) + real-model smoke (skip on download failure) |
| `tests/test_exact.py` | Create | All §18 patterns, alias map, suffix safety, negatives |
| `tests/test_retriever.py` | Modify | Stub records `using="dense"`; integration uses named-vector collection |
| `tests/test_hybrid.py` | Create | Mocked-client unit + Qdrant-gated integration |
| `tests/test_migration.py` | Create | Qdrant-gated migration roundtrip on a tiny collection |
| `tests/test_indexer.py` | Modify | Named-vector schema assertions + batched upsert unit test |
| `pyproject.toml` | Modify | Add `fastembed>=0.6` dependency |

---

### Task 1: BM25 sparse tokenizer (`app/retrieval/bm25.py`)

**Files:**
- Create: `app/retrieval/bm25.py`
- Create: `tests/test_bm25.py`
- Modify: `pyproject.toml` (dependency only)

**Interfaces:**
- Consumes: `qdrant_client.models.SparseVector`.
- Produces:
  - `class BM25Tokenizer`: `__init__(self, model_name: str = "Qdrant/bm25")`; `is_ready(self) -> bool`; `encode_documents(self, texts: list[str], *, batch_size: int = 64) -> list[SparseVector]`; `encode_queries(self, texts: list[str]) -> list[SparseVector]`.
  - `class SparseEncoder(Protocol)`: `encode_documents(...)`, `encode_queries(...)` — used as the type for `sparse_encoder` params in Tasks 2/3/6/7.

- [ ] **Step 1: Add the dependency**

Run: `uv add "fastembed>=0.6"`

Expected: `fastembed>=0.6` appears in `[project].dependencies`; uv.lock updated.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_bm25.py`:

```python
import numpy as np
import pytest
from qdrant_client.models import SparseVector

from app.retrieval.bm25 import BM25Tokenizer


class _FakeSparseEmbedding:
    indices = np.array([0, 2, 7])
    values = np.array([0.5, 0.25, 0.125])


class _FakeSparseModel:
    def __init__(self):
        self.doc_texts = []
        self.query_texts = []

    def embed(self, texts, batch_size=64):
        self.doc_texts.extend(texts)
        return [_FakeSparseEmbedding() for _ in texts]

    def query_embed(self, texts):
        self.query_texts.extend(texts)
        return [_FakeSparseEmbedding() for _ in texts]


def test_encode_documents_delegates_and_converts():
    tokenizer = BM25Tokenizer()
    tokenizer._model = _FakeSparseModel()
    out = tokenizer.encode_documents(["cara wudhu", "tata shalat"], batch_size=8)
    assert tokenizer._model.doc_texts == ["cara wudhu", "tata shalat"]
    assert out == [SparseVector(indices=[0, 2, 7], values=[0.5, 0.25, 0.125])] * 2


def test_encode_queries_delegates_and_converts():
    tokenizer = BM25Tokenizer()
    tokenizer._model = _FakeSparseModel()
    out = tokenizer.encode_queries(["cara wudhu"])
    assert tokenizer._model.query_texts == ["cara wudhu"]
    assert out == [SparseVector(indices=[0, 2, 7], values=[0.5, 0.25, 0.125])]


def test_is_ready_false_until_loaded():
    assert BM25Tokenizer().is_ready() is False


def test_real_model_smoke():
    try:
        tokenizer = BM25Tokenizer()
        vecs = tokenizer.encode_queries(["cara wudhu"])
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"fastembed BM25 unavailable: {exc}")
    assert len(vecs) == 1
    assert isinstance(vecs[0], SparseVector)
    assert len(vecs[0].indices) == len(vecs[0].values) > 0
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_bm25.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.bm25'`

- [ ] **Step 4: Write the implementation**

Create `app/retrieval/bm25.py`:

```python
from typing import Protocol

from qdrant_client.models import SparseVector


class SparseEncoder(Protocol):
    def encode_documents(self, texts: list[str], *, batch_size: int = 64) -> list[SparseVector]: ...
    def encode_queries(self, texts: list[str]) -> list[SparseVector]: ...


class BM25Tokenizer:
    def __init__(self, model_name: str = "Qdrant/bm25"):
        self.model_name = model_name
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def _load(self):
        if self._model is None:
            from fastembed import SparseTextEmbedding

            self._model = SparseTextEmbedding(model_name=self.model_name)
        return self._model

    def encode_documents(self, texts: list[str], *, batch_size: int = 64) -> list[SparseVector]:
        embeddings = self._load().embed(list(texts), batch_size=batch_size)
        return [self._to_sparse_vector(e) for e in embeddings]

    def encode_queries(self, texts: list[str]) -> list[SparseVector]:
        embeddings = self._load().query_embed(list(texts))
        return [self._to_sparse_vector(e) for e in embeddings]

    @staticmethod
    def _to_sparse_vector(embedding) -> SparseVector:
        indices = embedding.indices.tolist() if hasattr(embedding.indices, "tolist") else list(embedding.indices)
        values = embedding.values.tolist() if hasattr(embedding.values, "tolist") else list(embedding.values)
        return SparseVector(indices=[int(i) for i in indices], values=[float(v) for v in values])
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_bm25.py -v`
Expected: PASS (4 passed; the smoke downloads the ~few-MB BM25 model on first run)

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock app/retrieval/bm25.py tests/test_bm25.py
git commit -m "feat: BM25 sparse tokenizer via fastembed for hybrid retrieval"
```

---

### Task 2: Named vectors + batched upsert in `app/indexing/indexer.py`

**Files:**
- Modify: `app/indexing/indexer.py`
- Modify: `scripts/build_index.py`
- Modify: `tests/test_indexer.py`

**Interfaces:**
- Consumes: `SparseEncoder` protocol (Task 1); existing `make_point_id`, `build_payload`, `make_raw_locator`, `passage_prefix`.
- Produces:
  - `Indexer.ensure_collection(*, rebuild=False)` — creates schema `{"dense": VectorParams(size, COSINE), "sparse": SparseVectorParams()}` + keyword payload indexes on `source_type`, `source_key`, `source_id`, `reference`, `metadata.primary_reference`.
  - `Indexer.build(sources, embedder, *, sparse_encoder=None, rebuild=False, batch_size=32, progress=None) -> IndexStats` — same callers work; batches embed+upsert (dense always; sparse when `sparse_encoder` given).
  - `Indexer._upsert_chunk(chunk, source_key, embedder, sparse_encoder, batch_size)` — internal, unit-tested.
  - Consumed by Task 3 (`ensure_collection` reuse), Task 7 (eval CLI passes `sparse_encoder` for production collection).

- [ ] **Step 1: Update tests**

In `tests/test_indexer.py`, add after the existing imports:

```python
from qdrant_client import models


class _RecordingClient:
    def __init__(self):
        self.upserts = []

    def upsert(self, collection_name=None, points=None):
        self.upserts.append(points)


class _FakeSparseEncoder:
    def __init__(self):
        self.doc_texts = []

    def encode_documents(self, texts, *, batch_size=64):
        self.doc_texts.extend(texts)
        return [models.SparseVector(indices=[1], values=[1.0]) for _ in texts]
```

Add these tests:

```python
def test_upsert_chunk_batches_and_names_vectors():
    from app.indexing.embedding import FakeEmbedder
    from app.indexing.indexer import Indexer

    client = _RecordingClient()
    indexer = Indexer(client, collection="c", vector_size=768)
    docs = [_doc(f"quran:1:{i}") for i in (1, 2, 3)]
    chunk = [(d, "quran-uthmani-id.json") for d in docs]
    indexer._upsert_chunk(chunk, "quran_id", FakeEmbedder(dim=768), _FakeSparseEncoder(), batch_size=32)
    points = client.upserts[0]
    assert len(points) == 3
    assert all(set(p.vector) == {"dense", "sparse"} for p in points)
    assert all(len(p.vector["dense"]) == 768 for p in points)
    assert all(p.vector["sparse"].indices == [1] for p in points)
    assert [p.id for p in points] == [make_point_id("quran_id", f"quran:1:{i}") for i in (1, 2, 3)]


def test_upsert_chunk_skips_sparse_when_no_encoder():
    from app.indexing.embedding import FakeEmbedder
    from app.indexing.indexer import Indexer

    client = _RecordingClient()
    indexer = Indexer(client, collection="c", vector_size=768)
    chunk = [(_doc("quran:1:1"), "quran-uthmani-id.json")]
    indexer._upsert_chunk(chunk, "quran_id", FakeEmbedder(dim=768), None, batch_size=32)
    point = client.upserts[0][0]
    assert set(point.vector) == {"dense"}
```

Replace `test_indexer_roundtrip_and_filters` (whole function) with:

```python
def test_indexer_roundtrip_and_filters():
    client = _qdrant_or_skip()
    from app.indexing.indexer import Indexer, make_point_id

    indexer = Indexer(client, collection="test-islamic-sources", vector_size=768)
    indexer.ensure_collection(rebuild=True)
    from qdrant_client import models

    cfg = client.get_collection("test-islamic-sources").config.params.vectors
    assert isinstance(cfg, dict) and "dense" in cfg and "sparse" in cfg

    payload = {
        "source_key": "quran_id", "source_id": "quran:1:1", "source_type": "quran",
        "source_name": "Al-Quran", "reference": "QS. Al-Fatihah [1]:1",
        "arabic": "بِسْمِ اللهِ", "indonesian": "Dengan nama Allah", "english": None,
        "search_text": "x", "metadata": {"surah_id": 1},
        "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 1, "verse_id": 1},
    }
    point_id = make_point_id("quran_id", "quran:1:1")
    client.upsert("test-islamic-sources", [models.PointStruct(
        id=point_id,
        vector={"dense": [0.0] * 768, "sparse": models.SparseVector(indices=[1], values=[1.0])},
        payload=payload,
    )])
    fetched = client.retrieve("test-islamic-sources", ids=[point_id], with_payload=True, with_vectors=True)[0]
    assert fetched.payload == payload
    assert "dense" in fetched.vector and "sparse" in fetched.vector
    cnt = client.count("test-islamic-sources", count_filter=models.Filter(
        must=[models.FieldCondition(key="source_key", match=models.MatchValue(value="quran_id"))]
    ), exact=True).count
    assert cnt == 1
    client.delete_collection("test-islamic-sources")
```

Update `test_indexer_full_build_counts` (slow) to pass the fake sparse encoder:

```python
    stats = indexer.build(
        enabled_sources(ROOT / "config" / "sources.json"),
        FakeEmbedder(dim=768),
        sparse_encoder=_FakeSparseEncoder(),
        rebuild=True, batch_size=128,
    )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_indexer.py -v -m "not slow"`
Expected: FAIL — `_upsert_chunk` missing; roundtrip fails ("wrong input: Vector input expects named vectors") if Qdrant up.

- [ ] **Step 3: Implement the indexer changes**

In `app/indexing/indexer.py`, replace `ensure_collection` and `build` with (keep `count`, `_resolve_paths`, `_validate`, `_iter_all`, `_file_for`, `make_point_id`, `make_raw_locator` unchanged):

```python
    def ensure_collection(self, *, rebuild: bool = False) -> None:
        exists = self.client.collection_exists(self.collection)
        if exists and not rebuild:
            return
        if exists:
            self.client.delete_collection(self.collection)
        distance = getattr(models.Distance, self.distance.upper(), models.Distance.COSINE)
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config={
                "dense": models.VectorParams(size=self.vector_size, distance=distance),
                "sparse": models.SparseVectorParams(),
            },
        )
        for fname in ("source_type", "source_key", "source_id", "reference", "metadata.primary_reference"):
            try:
                self.client.create_payload_index(
                    collection_name=self.collection,
                    field_name=fname,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except ValueError:
                pass

    def build(self, sources, embedder, *, sparse_encoder=None, rebuild=False, batch_size=32, progress=None) -> IndexStats:
        self.ensure_collection(rebuild=rebuild)
        stats = IndexStats()
        for entry in sources:
            source_key = entry["id"]
            paths = self._resolve_paths(Path(entry.get("path", "")), entry.get("path_glob"))
            errors = self._validate(paths, entry)
            if errors:
                raise RuntimeError(f"{source_key}: validation failed:\n" + "\n".join(errors))
            chunk: list[tuple] = []
            done = 0
            for doc in self._iter_all(paths, entry):
                chunk.append((doc, self._file_for(doc, entry, paths)))
                if len(chunk) >= batch_size:
                    self._upsert_chunk(chunk, source_key, embedder, sparse_encoder, batch_size)
                    done += len(chunk)
                    chunk = []
                    if progress:
                        progress(source_key, done, done)
            if chunk:
                self._upsert_chunk(chunk, source_key, embedder, sparse_encoder, batch_size)
                done += len(chunk)
                if progress:
                    progress(source_key, done, done)
            stats.counts[source_key] = done
        stats.total = self.count()
        return stats

    def _upsert_chunk(self, chunk, source_key, embedder, sparse_encoder, batch_size) -> None:
        docs = [doc for doc, _ in chunk]
        dense = embedder.encode([passage_prefix(d.search_text) for d in docs], batch_size=batch_size)
        sparse = sparse_encoder.encode_documents([d.search_text for d in docs], batch_size=batch_size) if sparse_encoder else None
        points = []
        for i, (doc, file) in enumerate(chunk):
            vector = {"dense": dense[i]}
            if sparse is not None:
                vector["sparse"] = sparse[i]
            payload = build_payload(doc, source_key, make_raw_locator(doc, file=file))
            points.append(models.PointStruct(id=make_point_id(source_key, doc.source_id), vector=vector, payload=payload))
        self.client.upsert(collection_name=self.collection, points=points)
```

In `scripts/build_index.py`, add the import and pass the sparse encoder:

```python
from app.retrieval.bm25 import BM25Tokenizer
...
    stats = indexer.build(
        sources, embedder, sparse_encoder=BM25Tokenizer(),
        rebuild=args.rebuild, batch_size=args.batch_size, progress=progress,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_indexer.py -v -m "not slow"`
Expected: PASS (roundtrip passes when Qdrant up, skips otherwise)

- [ ] **Step 5: Commit**

```bash
git add app/indexing/indexer.py scripts/build_index.py tests/test_indexer.py
git commit -m "feat: named dense+sparse vectors and batched upserts in indexer"
```

---

### Task 3: Migration script (`scripts/migrate_collection.py`)

**Files:**
- Create: `scripts/migrate_collection.py`
- Create: `tests/test_migration.py`

**Interfaces:**
- Consumes: `Indexer.ensure_collection` (Task 2) for schema recreation; `BM25Tokenizer` (Task 1); payload `search_text` field (present on every point).
- Produces:
  - `migrate_collection(client, *, collection: str, sparse_encoder, vector_size: int = 768, batch_size: int = 256, force: bool = False) -> dict` — returns `{"total", "dense", "sparse"}` verification dict.
  - CLI: `scripts/migrate_collection.py [--qdrant-config] [--batch-size] [--force]`.
  - Consumed by Task 8 (one-time run against production `islamic-sources`).

- [ ] **Step 1: Write the failing test**

Create `tests/test_migration.py`:

```python
from pathlib import Path

from qdrant_client import QdrantClient, models

from scripts.migrate_collection import migrate_collection

ROOT = Path(__file__).resolve().parents[1]


class _FakeSparseEncoder:
    def encode_documents(self, texts, *, batch_size=64):
        return [models.SparseVector(indices=[1, 2], values=[1.0, 0.5]) for _ in texts]


def _qdrant_or_skip():
    import pytest

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_migrate_old_collection_to_named_vectors():
    client = _qdrant_or_skip()
    collection = "test-migration"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=models.VectorParams(size=8, distance=models.Distance.COSINE),
    )
    try:
        payloads = [
            {"source_id": "quran:1:1", "search_text": "text one"},
            {"source_id": "quran:1:2", "search_text": "text two"},
        ]
        client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=i, vector=[float(i)] * 8, payload=p)
                for i, p in enumerate(payloads)
            ],
        )
        result = migrate_collection(client, collection=collection, sparse_encoder=_FakeSparseEncoder(), vector_size=8)
        assert result == {"total": 2, "dense": True, "sparse": True}
        cfg = client.get_collection(collection).config.params.vectors
        assert isinstance(cfg, dict) and "dense" in cfg and "sparse" in cfg
        fetched = client.retrieve(collection, ids=[0], with_vectors=True, with_payload=True)[0]
        assert fetched.vector["dense"] == [0.0] * 8
        assert fetched.vector["sparse"].indices == [1, 2]
        assert fetched.payload["search_text"] == "text one"
    finally:
        client.delete_collection(collection)


def test_migrate_refuses_named_vector_collection_without_force():
    client = _qdrant_or_skip()
    collection = "test-migration-named"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config={
            "dense": models.VectorParams(size=8, distance=models.Distance.COSINE),
            "sparse": models.SparseVectorParams(),
        },
    )
    try:
        import pytest

        with pytest.raises(RuntimeError, match="already has named vectors"):
            migrate_collection(client, collection=collection, sparse_encoder=_FakeSparseEncoder(), vector_size=8)
    finally:
        client.delete_collection(collection)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_migration.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.migrate_collection'` (or SKIP if Qdrant down; re-verify in Task 8 with Qdrant up).

- [ ] **Step 3: Write the implementation**

Create `scripts/migrate_collection.py`:

```python
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient, models

from app.indexing.indexer import Indexer
from app.retrieval.bm25 import BM25Tokenizer


def migrate_collection(client, *, collection: str, sparse_encoder, vector_size: int = 768, batch_size: int = 256, force: bool = False) -> dict:
    if not client.collection_exists(collection):
        raise RuntimeError(f"collection {collection} does not exist")
    cfg = client.get_collection(collection).config.params.vectors
    if isinstance(cfg, dict) and "dense" in cfg and not force:
        raise RuntimeError(f"collection {collection} already has named vectors; pass force=True to re-migrate")

    points = []
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=collection,
            limit=batch_size,
            offset=offset,
            with_vectors=True,
            with_payload=True,
        )
        points.extend(page)
        if offset is None:
            break
    if not points:
        raise RuntimeError(f"collection {collection} is empty; nothing to migrate")

    client.delete_collection(collection)
    indexer = Indexer(client, collection=collection, vector_size=vector_size)
    indexer.ensure_collection()

    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=p.id, vector={"dense": p.vector}, payload=p.payload)
                for p in batch
            ],
        )

    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        texts = [p.payload["search_text"] for p in batch]
        sparse = sparse_encoder.encode_documents(texts, batch_size=batch_size)
        client.update_vectors(
            collection_name=collection,
            points=[
                models.PointVectors(id=p.id, vector={"sparse": sv})
                for p, sv in zip(batch, sparse)
            ],
        )

    total = client.count(collection, exact=True).count
    spot = client.retrieve(collection, ids=[points[0].id], with_vectors=True)[0]
    return {"total": total, "dense": "dense" in spot.vector, "sparse": "sparse" in spot.vector}


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate the production collection to named dense+sparse vectors.")
    parser.add_argument("--qdrant-config", default=PROJECT_ROOT / "config" / "qdrant.json", type=Path)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--force", action="store_true", help="re-migrate even if named vectors exist")
    args = parser.parse_args()

    qdrant_cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    try:
        result = migrate_collection(
            client,
            collection=qdrant_cfg["collection"],
            sparse_encoder=BM25Tokenizer(),
            vector_size=qdrant_cfg["vector_size"],
            batch_size=args.batch_size,
            force=args.force,
        )
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"migrated {qdrant_cfg['collection']}: total={result['total']} dense={result['dense']} sparse={result['sparse']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Note: `with_payload=True` scrolls include `search_text`, so the sparse pass tokenizes exactly the text a fresh build would use. First run downloads the fastembed BM25 model (one-time, few MB).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_migration.py -v`
Expected: PASS (Qdrant up) or SKIP (Docker down — rerun in Task 8).

- [ ] **Step 5: Commit**

```bash
git add scripts/migrate_collection.py tests/test_migration.py
git commit -m "feat: migration script for named dense+sparse vector schema"
```

---

### Task 4: Exact reference detection (`app/retrieval/exact.py`)

**Files:**
- Create: `app/retrieval/exact.py`
- Create: `tests/test_exact.py`

**Interfaces:**
- Consumes: nothing internal (stdlib only).
- Produces:
  - `@dataclass(frozen=True) ExactMatch`: `kind: str` (`"quran" | "bukhari"`), `source_id: str | None = None`, `reference_number: str | None = None`, `matched_text: str = ""`.
  - `normalize_alias(text: str) -> str` — NFD → strip combining marks → lowercase → `-`→space → collapse whitespace.
  - `build_surah_alias_map(metadata_iter) -> dict[str, tuple[int, bool]]` — alias → `(surah_id, is_translation)` from metadata keys `surah_name`, `surah_name_ar`, `surah_translation`; translation aliases flagged weak.
  - `class ExactDetector`: `__init__(self, alias_map: dict[str, tuple[int, bool]] | None = None)`; `detect(self, query: str) -> list[ExactMatch]` (deduped); `@classmethod from_index(cls, client, collection: str) -> "ExactDetector"` (scrolls quran payload metadata with `source_type == "quran"` filter).
  - Consumed by Task 6 (`HybridRetriever`) and Task 7 (eval CLI).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_exact.py`:

```python
from app.retrieval.exact import ExactDetector, ExactMatch, build_surah_alias_map, normalize_alias

ALIAS_METADATA = [
    {"surah_id": 2, "surah_name": "Al-Baqarah", "surah_name_ar": "الْبَقَرَةِ", "surah_translation": "Sapi Betina"},
    {"surah_id": 5, "surah_name": "Al-Ma'idah", "surah_name_ar": "الْمَائِدَةِ", "surah_translation": "Hidangan"},
]


def _detector() -> ExactDetector:
    return ExactDetector(build_surah_alias_map(ALIAS_METADATA))


def test_normalize_alias():
    assert normalize_alias("Al-Baqarah") == "al baqarah"
    assert normalize_alias("الْبَقَرَةِ") == "البقرة"
    assert normalize_alias("  Sapi   Betina ") == "sapi betina"


def test_alias_map_keys():
    alias_map = build_surah_alias_map(ALIAS_METADATA)
    assert alias_map["al baqarah"] == (2, False)
    assert alias_map["البقرة"] == (2, False)
    assert alias_map["sapi betina"] == (2, True)
    assert alias_map["al maidah"] == (5, False)


def test_qs_numeric_patterns():
    detector = _detector()
    for query in ("QS 2:183", "Q.S. 2:183", "qs. 2.183"):
        matches = detector.detect(f"Apa isi {query}?")
        assert any(m.kind == "quran" and m.source_id == "quran:2:183" for m in matches), query


def test_surah_number_ayat_pattern():
    for query in ("Surah 5 ayat 6", "Surat 5 ayat 6"):
        matches = _detector().detect(f"Baca {query}")
        assert any(m.kind == "quran" and m.source_id == "quran:5:6" for m in matches), query


def test_surah_name_patterns():
    detector = _detector()
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah 183"
               for m in detector.detect("Lihat Al-Baqarah 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah 183"
               for m in detector.detect("Surah Al-Baqarah 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "al baqarah ayat 183"
               for m in detector.detect("al baqarah ayat 183"))
    assert any(m.source_id == "quran:2:183" and m.matched_text == "البقرة 183"
               for m in detector.detect("ما معنى البقرة 183؟"))


def test_translation_alias_requires_surah_or_ayat():
    detector = _detector()
    assert any(m.source_id == "quran:2:183" for m in detector.detect("Surah Sapi Betina 183"))
    assert any(m.source_id == "quran:2:183" for m in detector.detect("sapi betina ayat 183"))
    assert detector.detect("hidangan 3 menu") == []


def test_bukhari_patterns():
    for query in ("HR Bukhari 5", "Hadis Bukhari 5", "Hadits Bukhari 5", "Shahih Bukhari 5", "Bukhari 5"):
        matches = _detector().detect(f"Apa isi {query}?")
        assert any(m.kind == "bukhari" and m.reference_number == "5" for m in matches), query


def test_suffix_safe_bukhari():
    assert _detector().detect("Bukhari 690b") == []


def test_no_number_no_match():
    assert _detector().detect("apa hukum Bukhari") == []
    assert _detector().detect("") == []
    assert _detector().detect("QS 2") == []


def test_out_of_range_quran_still_detected():
    matches = _detector().detect("QS 999:1")
    assert any(m.kind == "quran" and m.source_id == "quran:999:1" for m in matches)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_exact.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.exact'`

- [ ] **Step 3: Write the implementation**

Create `app/retrieval/exact.py`:

```python
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

_QURAN_QS_RE = re.compile(r"\bq\.?\s*s\.?\s*(\d{1,3})\s*[:.]\s*(\d{1,3})\b", re.I)
_QURAN_SURAH_NUM_RE = re.compile(r"\bsura[th]?\s+(\d{1,3})\s+ayat\s+(\d{1,3})\b", re.I)
_BUKHARI_PREFIX_RE = re.compile(r"\b(?:hr\.?|hadis|hadits|hadith|shahih|sahih)\s+(?:al-?\s*)?bu[hk]hari\s+(\d{1,4})\b(?![a-z])", re.I)
_BUKHARI_BARE_RE = re.compile(r"\bbu[hk]hari\s+(\d{1,4})\b(?![a-z])", re.I)
_VERSE_AFTER_ALIAS_RE = re.compile(r"\s*(?:ayat\s+)?(\d{1,3})")


@dataclass(frozen=True)
class ExactMatch:
    kind: str
    source_id: str | None = None
    reference_number: str | None = None
    matched_text: str = ""


def normalize_alias(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = stripped.lower().replace("-", " ")
    return " ".join(lowered.split())


def build_surah_alias_map(metadata_iter: Iterable[dict]) -> dict[str, tuple[int, bool]]:
    alias_map: dict[str, tuple[int, bool]] = {}
    for md in metadata_iter:
        surah_id = md.get("surah_id")
        if not isinstance(surah_id, int):
            continue
        for key, is_translation in (("surah_name", False), ("surah_name_ar", False), ("surah_translation", True)):
            name = md.get(key)
            if not name:
                continue
            alias = normalize_alias(str(name))
            if alias:
                alias_map.setdefault(alias, (surah_id, is_translation))
    return alias_map


class ExactDetector:
    def __init__(self, alias_map: dict[str, tuple[int, bool]] | None = None):
        self.alias_map = dict(alias_map or {})

    @classmethod
    def from_index(cls, client, collection: str) -> "ExactDetector":
        from qdrant_client import models

        metadata: list[dict] = []
        offset = None
        while True:
            page, offset = client.scroll(
                collection_name=collection,
                limit=1000,
                offset=offset,
                with_vectors=False,
                with_payload=["metadata"],
                scroll_filter=models.Filter(
                    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="quran"))]
                ),
            )
            metadata.extend(p.payload.get("metadata") or {} for p in page)
            if offset is None:
                break
        return cls(build_surah_alias_map(metadata))

    def detect(self, query: str) -> list[ExactMatch]:
        norm = normalize_alias(query)
        matches: list[ExactMatch] = []
        if not norm:
            return matches

        for m in _QURAN_QS_RE.finditer(norm):
            matches.append(ExactMatch(kind="quran", source_id=f"quran:{m.group(1)}:{m.group(2)}", matched_text=m.group(0)))
        for m in _QURAN_SURAH_NUM_RE.finditer(norm):
            matches.append(ExactMatch(kind="quran", source_id=f"quran:{m.group(1)}:{m.group(2)}", matched_text=m.group(0)))

        for alias, (surah_id, is_translation) in sorted(self.alias_map.items(), key=lambda kv: len(kv[0]), reverse=True):
            pos = norm.find(alias)
            while pos != -1:
                start_ok = pos == 0 or not norm[pos - 1].isalnum()
                end = pos + len(alias)
                end_ok = end == len(norm) or not norm[end].isalnum()
                if start_ok and end_ok:
                    m = _VERSE_AFTER_ALIAS_RE.match(norm[end:])
                    if m:
                        before = norm[max(0, pos - 7) : pos].rstrip()
                        has_ayat = "ayat" in norm[end : end + m.end()].lower()
                        if not is_translation or before.endswith(("surah", "surat")) or has_ayat:
                            matched = norm[pos : end + m.end()].strip()
                            matches.append(ExactMatch(kind="quran", source_id=f"quran:{surah_id}:{m.group(1)}", matched_text=matched))
                pos = norm.find(alias, pos + 1)

        for m in _BUKHARI_PREFIX_RE.finditer(norm):
            matches.append(ExactMatch(kind="bukhari", reference_number=m.group(1), matched_text=m.group(0)))
        for m in _BUKHARI_BARE_RE.finditer(norm):
            matches.append(ExactMatch(kind="bukhari", reference_number=m.group(1), matched_text=m.group(0)))

        seen: set[tuple] = set()
        unique: list[ExactMatch] = []
        for match in matches:
            key = (match.kind, match.source_id, match.reference_number)
            if key not in seen:
                seen.add(key)
                unique.append(match)
        return unique
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_exact.py -v`
Expected: PASS (11 tests)

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/exact.py tests/test_exact.py
git commit -m "feat: exact reference detection for QS and Bukhari citations"
```

### Task 5: `Retriever` named-vector fix + `hit_from_payload` extraction

**Files:**
- Modify: `app/retrieval/retriever.py`
- Modify: `tests/test_retriever.py`

**Interfaces:**
- Consumes: existing `RetrievalHit` dataclass, `ModelSpec`.
- Produces:
  - `hit_from_payload(payload: dict, *, rank: int, score: float) -> RetrievalHit` — module-level, payload→hit mapping (was inline in `search`).
  - `Retriever.search` now passes `using="dense"` to `query_points` (required on named-vector collections). Public signature unchanged.
  - Consumed by Task 6 (hybrid imports `hit_from_payload`) and Task 7 (dense A/B path).

- [ ] **Step 1: Update tests**

In `tests/test_retriever.py`, update the stub to record `using`:

```python
class _StubClient:
    def __init__(self, payloads):
        self._payloads = payloads
        self.using = None

    def query_points(self, collection_name=None, query=None, using=None, limit=None, with_payload=None):
        from qdrant_client.models import ScoredPoint

        self.using = using
        points = [
            ScoredPoint(id=i, version=0, score=0.9 - i * 0.1, payload=self._payloads[i])
            for i in range(min(limit, len(self._payloads)))
        ]
        return type("QueryResponse", (), {"points": points})()
```

Add assertion in `test_e5_query_prefix_applied_and_hits_mapped`:

```python
    assert client.using == "dense"
```

Replace the integration test's collection setup and upsert with named vectors (rest of the test body unchanged):

```python
    client.create_collection(
        collection_name=collection,
        vectors_config={"dense": models.VectorParams(size=768, distance=models.Distance.COSINE)},
    )
    ...
        points = [
            models.PointStruct(id=i, vector={"dense": embedder.encode([f"passage {p['reference']}"])[0]}, payload=p)
            for i, p in enumerate(payloads)
        ]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_retriever.py -v`
Expected: FAIL — `hit_from_payload` import/assert failures; `using` never recorded (None != "dense").

- [ ] **Step 3: Implement**

Replace the hit-mapping block in `app/retrieval/retriever.py`:

```python
def hit_from_payload(payload: dict, *, rank: int, score: float) -> RetrievalHit:
    return RetrievalHit(
        rank=rank,
        score=score,
        source_key=payload["source_key"],
        source_id=payload["source_id"],
        source_type=payload["source_type"],
        source_name=payload["source_name"],
        reference=payload["reference"],
        arabic=payload["arabic"],
        indonesian=payload.get("indonesian"),
        english=payload.get("english"),
        metadata=payload["metadata"],
        raw_locator=payload["raw_locator"],
    )


class Retriever:
    def __init__(self, client, *, collection: str, embedder, spec: ModelSpec):
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.spec = spec

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        text = query
        if self.spec.query_prefix:
            text = f"{self.spec.query_prefix}{text}"
        vector = self.embedder.encode([text])[0]
        response = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            using="dense",
            limit=top_k,
            with_payload=True,
        )
        return [
            hit_from_payload(point.payload, rank=rank, score=float(point.score))
            for rank, point in enumerate(response.points, start=1)
        ]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_retriever.py -v`
Expected: PASS (integration roundtrip passes when Qdrant up)

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/retriever.py tests/test_retriever.py
git commit -m "feat: extract hit_from_payload and use named dense vector in Retriever"
```

---

### Task 6: `HybridRetriever` (`app/retrieval/hybrid.py`)

**Files:**
- Create: `app/retrieval/hybrid.py`
- Create: `tests/test_hybrid.py`

**Interfaces:**
- Consumes: `hit_from_payload`, `RetrievalHit` (Task 5); `ExactDetector`, `ExactMatch` (Task 4); `query_prefix` from `app.indexing.embedding`; `ModelSpec`; `SparseEncoder` protocol (Task 1); optional `SynonymExpander`.
- Produces:
  - `QURAN_FILTER` / `BUKHARI_FILTER` module constants (`models.Filter` on `source_type == "quran"` / `"hadith"`).
  - `class HybridRetriever`: `__init__(self, client, *, collection, embedder, spec, sparse_encoder, detector=None, expander=None)`; `search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]`; private `_exact_hits(query)`, `_lookup(match)`, `_scroll_payloads(payload_filter, limit)`.
  - Consumed by Task 7 (eval CLI hybrid mode).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_hybrid.py`:

```python
from qdrant_client import models

from app.retrieval.exact import ExactDetector
from app.retrieval.hybrid import BUKHARI_FILTER, QURAN_FILTER, HybridRetriever
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import RetrievalHit

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا الَّذِينَ آمَنُوا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-10:row-85",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 5 (Book 4, Hadith 137)",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["5"], "raw_reference": "Sahih al-Bukhari 5"},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 137},
}


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _RecordingEmbedder:
    def __init__(self):
        self.texts = []

    def encode(self, texts, *, batch_size=32):
        self.texts.extend(texts)
        return [[0.5] * 768 for _ in texts]


class _FakeSparseEncoder:
    def __init__(self):
        self.query_texts = []

    def encode_documents(self, texts, *, batch_size=64):
        return [models.SparseVector(indices=[1], values=[1.0]) for _ in texts]

    def encode_queries(self, texts):
        self.query_texts.extend(texts)
        return [models.SparseVector(indices=[1], values=[1.0]) for _ in texts]


class _Expander:
    def expand(self, query):
        return query + " wudu"


class _RecordingClient:
    def __init__(self, points):
        self._points = points
        self.query_calls = []
        self.scroll_calls = []

    def query_points(self, collection_name=None, query=None, using=None, prefetch=None, limit=None, with_payload=None):
        self.query_calls.append({"query": query, "prefetch": prefetch, "limit": limit})
        scored = [
            models.ScoredPoint(id=i, version=0, score=0.8, payload=p.payload)
            for i, p in enumerate(self._points)
        ]
        return type("QueryResponse", (), {"points": scored})()

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        self.scroll_calls.append(scroll_filter)
        result = []
        for p in self._points:
            if self._matches(scroll_filter, p.payload):
                result.append(p)
        return result, None

    @staticmethod
    def _matches(scroll_filter, payload):
        for cond in scroll_filter.must:
            if cond.key == "source_id" and payload["source_id"] != cond.match.value:
                return False
            if cond.key == "metadata.primary_reference" and payload["metadata"].get("primary_reference") != cond.match.value:
                return False
            if cond.key == "source_type" and payload["source_type"] != cond.match.value:
                return False
        return True


def _hybrid(client, detector=None, expander=None):
    return HybridRetriever(
        client, collection="c",
        embedder=_RecordingEmbedder(),
        spec=MODEL_CATALOG["e5-base"],
        sparse_encoder=_FakeSparseEncoder(),
        detector=detector,
        expander=expander,
    )


def test_prefetch_structure_rrf_and_expansion():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, expander=_Expander())
    hits = hybrid.search("cara wudhu", top_k=10)
    call = client.query_calls[0]
    assert isinstance(call["query"], models.FusionQuery)
    assert call["query"].fusion == models.Fusion.RRF
    assert len(call["prefetch"]) == 4
    assert [p.using for p in call["prefetch"]] == ["dense", "dense", "sparse", "sparse"]
    assert [p.limit for p in call["prefetch"]] == [15, 20, 15, 20]
    assert [p.filter for p in call["prefetch"]] == [QURAN_FILTER, BUKHARI_FILTER, QURAN_FILTER, BUKHARI_FILTER]
    assert hybrid.embedder.texts == ["query: cara wudhu"]
    assert hybrid.sparse_encoder.query_texts == ["cara wudhu wudu"]
    assert [h.rank for h in hits] == [1, 2]
    assert all(isinstance(h, RetrievalHit) for h in hits)


def test_dedupe_by_source_id_keeps_first():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(QURAN_PAYLOAD)])
    hits = _hybrid(client).search("q", top_k=10)
    assert [h.source_id for h in hits] == ["quran:5:6"]


def test_exact_quran_hit_prepended_with_rank_0():
    client = _RecordingClient([_Point(QURAN_PAYLOAD), _Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("QS 5:6", top_k=10)
    assert hits[0].rank == 0
    assert hits[0].source_id == "quran:5:6"
    assert hits[0].score == 1.0
    assert [h.source_id for h in hits] == ["quran:5:6", "bukhari:book-10:row-85"]


def test_exact_bukhari_validated_against_raw_reference():
    client = _RecordingClient([_Point(BUKHARI_PAYLOAD)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("HR Bukhari 5", top_k=10)
    assert hits[0].rank == 0
    assert hits[0].source_id == "bukhari:book-10:row-85"


def test_exact_bukhari_rejected_when_raw_reference_mismatches():
    payload = {**BUKHARI_PAYLOAD, "metadata": {"primary_reference": ["5"], "raw_reference": "Sahih al-Bukhari 6"}}
    client = _RecordingClient([_Point(payload)])
    hybrid = _hybrid(client, detector=ExactDetector({}))
    hits = hybrid.search("HR Bukhari 5", top_k=10)
    assert all(h.rank != 0 for h in hits)


def test_no_detector_skips_exact():
    client = _RecordingClient([_Point(QURAN_PAYLOAD)])
    hits = _hybrid(client).search("QS 5:6", top_k=10)
    assert [h.rank for h in hits] == [1]


def _qdrant_or_skip():
    import pytest
    from qdrant_client import QdrantClient

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_hybrid_integration_named_vectors():
    client = _qdrant_or_skip()
    collection = "test-hybrid"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(collection_name=collection, vectors_config={
        "dense": models.VectorParams(size=768, distance=models.Distance.COSINE),
        "sparse": models.SparseVectorParams(),
    })
    try:
        from app.indexing.embedding import FakeEmbedder
        from app.indexing.indexer import make_point_id

        embedder = FakeEmbedder(dim=768)
        sparse = _FakeSparseEncoder()
        payloads = [QURAN_PAYLOAD, BUKHARI_PAYLOAD]
        points = [
            models.PointStruct(
                id=make_point_id(p["source_key"], p["source_id"]),
                vector={
                    "dense": embedder.encode([f"passage {p['reference']}"])[0],
                    "sparse": sparse.encode_queries([p["search_text"]])[0],
                },
                payload=p,
            )
            for p in payloads
        ]
        client.upsert(collection_name=collection, points=points)
        hybrid = HybridRetriever(
            client, collection=collection, embedder=embedder,
            spec=MODEL_CATALOG["e5-base"], sparse_encoder=sparse, detector=ExactDetector({}),
        )
        exact = hybrid.search("QS 5:6", top_k=10)
        assert exact[0].rank == 0 and exact[0].source_id == "quran:5:6"
        fused = hybrid.search("cara wudhu", top_k=10)
        assert 1 <= len(fused) <= 2
        assert all(isinstance(h, RetrievalHit) for h in fused)
    finally:
        client.delete_collection(collection)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_hybrid.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.hybrid'`

- [ ] **Step 3: Write the implementation**

Create `app/retrieval/hybrid.py`:

```python
from qdrant_client import models

from app.indexing.embedding import query_prefix
from app.retrieval.exact import ExactMatch
from app.retrieval.retriever import RetrievalHit, hit_from_payload

QURAN_FILTER = models.Filter(
    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="quran"))]
)
BUKHARI_FILTER = models.Filter(
    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="hadith"))]
)


class HybridRetriever:
    def __init__(self, client, *, collection, embedder, spec, sparse_encoder, detector=None, expander=None):
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.spec = spec
        self.sparse_encoder = sparse_encoder
        self.detector = detector
        self.expander = expander

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        exact_hits = self._exact_hits(query) if self.detector is not None else []
        dense_vec = self.embedder.encode([query_prefix(query)])[0]
        sparse_text = self.expander.expand(query) if self.expander else query
        sparse_vec = self.sparse_encoder.encode_queries([sparse_text])[0]
        response = self.client.query_points(
            collection_name=self.collection,
            prefetch=[
                models.Prefetch(query=dense_vec, using="dense", limit=15, filter=QURAN_FILTER),
                models.Prefetch(query=dense_vec, using="dense", limit=20, filter=BUKHARI_FILTER),
                models.Prefetch(query=sparse_vec, using="sparse", limit=15, filter=QURAN_FILTER),
                models.Prefetch(query=sparse_vec, using="sparse", limit=20, filter=BUKHARI_FILTER),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        hits: list[RetrievalHit] = []
        seen: set[str] = set()
        for h in exact_hits:
            seen.add(h.source_id)
            hits.append(h)
        for rank, point in enumerate(response.points, start=1):
            payload = point.payload
            if payload["source_id"] in seen:
                continue
            seen.add(payload["source_id"])
            hits.append(hit_from_payload(payload, rank=rank, score=float(point.score)))
        return hits[:top_k]

    def _exact_hits(self, query: str) -> list[RetrievalHit]:
        hits: list[RetrievalHit] = []
        for match in self.detector.detect(query):
            for point in self._lookup(match):
                hits.append(hit_from_payload(point.payload, rank=0, score=1.0))
        seen: set[str] = set()
        unique: list[RetrievalHit] = []
        for h in hits:
            if h.source_id not in seen:
                seen.add(h.source_id)
                unique.append(h)
        return unique

    def _lookup(self, match: ExactMatch):
        if match.kind == "quran":
            points = self._scroll_payloads(
                models.Filter(
                    must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=match.source_id))]
                ),
                limit=10,
            )
            points.sort(key=lambda p: p.payload.get("source_key") != "quran_id")
            return points
        number = match.reference_number
        points = self._scroll_payloads(
            models.Filter(
                must=[models.FieldCondition(key="metadata.primary_reference", match=models.MatchValue(value=[str(number)]))]
            ),
            limit=50,
        )
        return [
            p
            for p in points
            if str(number) in str(p.payload.get("metadata", {}).get("raw_reference", ""))
        ]

    def _scroll_payloads(self, payload_filter, limit: int):
        page, _ = self.client.scroll(
            collection_name=self.collection,
            limit=limit,
            with_payload=True,
            scroll_filter=payload_filter,
        )
        return page
```

Runtime note: the bukhari payload stores `primary_reference` as a JSON array (e.g. `["5"]`). The `MatchValue(value=[str(number)])` filter relies on exact array equality. If the exact-reference smoke in Task 8 shows no rank-0 hits for "HR Bukhari N", change that filter to `models.MatchAny(any=[[str(number)]])` and re-run.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_hybrid.py -v`
Expected: PASS (7 unit tests; integration passes when Qdrant up, skips otherwise)

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/hybrid.py tests/test_hybrid.py
git commit -m "feat: hybrid retriever with exact detection and RRF fusion"
```

---

### Task 7: `--mode dense|hybrid|both` in `scripts/evaluate_retrieval.py`

**Files:**
- Modify: `scripts/evaluate_retrieval.py`

**Interfaces:**
- Consumes: `BM25Tokenizer` (Task 1), `Indexer.build(sparse_encoder=...)` (Task 2), `ExactDetector.from_index` (Task 4), `Retriever` (Task 5), `HybridRetriever` (Task 6), existing helpers `_metrics_for`, `_first_hit_rank`, `_snip`, `_esc`, `_collect_source_ids`, `_build_collection`.
- Produces: CLI `--mode dense|hybrid|both` (default `both`); A/B summary table (per-run rows incl. `hybrid (BM25+RRF)`), per-question report sections per run, exact-reference smoke section, A/B summary CSV at `evaluation/results/{date}-hybrid-ab-summary.csv`.

- [ ] **Step 1: Verify current behavior baseline**

Run: `uv run python scripts/evaluate_retrieval.py --mode bogus`
Expected: exit code 2 with argparse usage error ("invalid choice") — confirms `--mode` does not exist yet.

- [ ] **Step 2: Implement**

In `scripts/evaluate_retrieval.py`:

(a) Add `import csv` at the top with the other stdlib imports.

(b) Add helpers after `_first_hit_rank`:

```python
def _run_label(key: str, variant: str) -> str:
    if key == "hybrid":
        return "hybrid (BM25+RRF)"
    if variant == "expanded":
        return f"{key} (expanded)"
    return f"{key} (base)"
```

(c) Extend `_build_collection` with a `sparse_encoder` kwarg and pass it through to `Indexer.build`:

```python
def _build_collection(client, key, spec, base_collection, production_model_id, sources, rebuild, batch_size, sparse_encoder=None):
    collection = base_collection if spec.model_id == production_model_id else f"{base_collection}-{key}"
    exists = client.collection_exists(collection)
    if exists and not rebuild:
        return collection, False
    print(f"building collection {collection} with {spec.model_id} ...", flush=True)
    embedder = MultilingualE5Embedder(model_name=spec.model_id)
    indexer = Indexer(client, collection=collection, vector_size=spec.dim)
    indexer.build(
        sources, embedder, sparse_encoder=sparse_encoder, rebuild=rebuild, batch_size=batch_size,
        progress=lambda source_key, done, total: print(f"  {source_key}: {done}", flush=True),
    )
    return collection, True
```

(Note: the previous `_build_collection` already constructed `Indexer` and called `indexer.build(...)`; only add the kwarg.)

(d) Replace `_print_terminal` and `_write_report`:

```python
def _print_terminal(runs, summaries, questions, results):
    print("\nSummary (A/B):")
    print(f"  {'run':<24} {'recall@5':>9} {'recall@10':>10} {'MRR@5':>8}")
    for key, variant in runs:
        r5, r10, mrr = summaries[(key, variant)]
        print(f"  {_run_label(key, variant):<24} {r5:>9.3f} {r10:>10.3f} {mrr:>8.3f}")
    print("\nPer-question first-hit rank ('-' = miss):")
    for q in questions:
        expected = set(q["expected"])
        parts = [f"{q['id']} [{q['language']}] {q['question'][:44]}"]
        for key, variant in runs:
            r = _first_hit_rank(results[(key, variant)][q["id"]], expected)
            col = "hybrid" if key == "hybrid" else f"{key}{'/e' if variant == 'expanded' else ''}"
            parts.append(f"{col}={r}")
        print("  " + " | ".join(parts))


def _write_report(path, runs, summaries, questions, results, top_k, expansion_mode, exact_smoke):
    lines = [
        f"# Retrieval Evaluation — {date.today().isoformat()}",
        "",
        f"- Runs: {', '.join(_run_label(k, v) for k, v in runs)} (top-k: {top_k})",
        f"- Questions: {len(questions)}",
        f"- Expansion: {expansion_mode}",
        "",
        "## Summary (A/B)",
        "",
        "| run | recall@5 | recall@10 | MRR@5 |",
        "|---|---|---|---|",
    ]
    for key, variant in runs:
        r5, r10, mrr = summaries[(key, variant)]
        lines.append(f"| {_run_label(key, variant)} | {r5:.3f} | {r10:.3f} | {mrr:.3f} |")
    if exact_smoke:
        lines += ["", "## Exact reference detection smoke", "", "| query | exact hits (rank 0) |", "|---|---|"]
        for probe, hits in exact_smoke:
            cell = "; ".join(f"{h.source_id} — {h.reference}" for h in hits) or "none"
            lines.append(f"| {_esc(probe)} | {_esc(cell)} |")
    for q in questions:
        lines += [f"## {q['id']} [{q['language']}] {q['question']}", "", f"Expected: {', '.join(q['expected'])}"]
        for key, variant in runs:
            lines += ["", f"### {_run_label(key, variant)}", "", "| rank | score | source | reference | text | translation |", "|---|---|---|---|---|---|"]
            for h in results[(key, variant)][q["id"]]:
                translation = h.indonesian or h.english or ""
                lines.append(
                    f"| {h.rank} | {h.score:.4f} | {_esc(h.source_name)} | {_esc(h.reference)} | {_esc(_snip(h.arabic))} | {_esc(_snip(translation))} |"
                )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
```

(e) Replace the second half of `main()` (from `parser.add_argument("--expansion"...)` through the end) with:

```python
    parser.add_argument("--mode", choices=("dense", "hybrid", "both"), default="both",
                        help="dense: baseline only; hybrid: BM25+RRF only; both: A/B comparison")
    parser.add_argument("--expansion", choices=("compare", "none", "expanded"), default="compare")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()

    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    unknown = [k for k in args.models.split(",") if k not in MODEL_CATALOG]
    if unknown:
        print(f"error: unknown models: {', '.join(unknown)}. available: {', '.join(MODEL_CATALOG)}", file=sys.stderr)
        return 1
    model_keys = args.models.split(",")

    questions = _read_json(args.questions)
    if not (20 <= len(questions) <= 30):
        print(f"warning: expected 20-30 questions, found {len(questions)}")
    for q in questions:
        for field in ("id", "language", "question", "expected"):
            if field not in q:
                print(f"error: question missing field {field!r}", file=sys.stderr)
                return 1

    sources = enabled_sources(args.config)
    base_collection = qdrant_cfg["collection"]
    production_model_id = qdrant_cfg["embedding_model"]
    production_key = next(k for k, v in MODEL_CATALOG.items() if v.model_id == production_model_id)
    include_hybrid = args.mode in ("hybrid", "both")
    if include_hybrid:
        non_prod = [k for k in model_keys if MODEL_CATALOG[k].model_id != production_model_id]
        if non_prod:
            print(f"warning: hybrid mode uses the production collection only; ignoring models: {', '.join(non_prod)}")
            model_keys = [production_key]

    hybrid_sparse = None
    if include_hybrid:
        from app.retrieval.bm25 import BM25Tokenizer

        hybrid_sparse = BM25Tokenizer()

    collections: dict[str, str] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        needs_sparse = include_hybrid and spec.model_id == production_model_id
        collection, _ = _build_collection(
            client, key, spec, base_collection, production_model_id, sources, args.rebuild, args.batch_size,
            sparse_encoder=hybrid_sparse if needs_sparse else None,
        )
        total = client.count(collection, exact=True).count
        if total != EXPECTED_TOTAL:
            print(f"warning: collection {collection} has {total} points, expected {EXPECTED_TOTAL}")
        collections[key] = collection

    known_ids = _collect_source_ids(client, collections[model_keys[0]])
    for q in questions:
        missing = [sid for sid in q["expected"] if sid not in known_ids]
        if missing:
            print(f"warning: {q['id']}: expected ids missing from index: {', '.join(missing)}")

    expander = SynonymExpander(args.synonyms) if args.expansion != "none" else None

    hybrid_retriever = None
    if include_hybrid:
        from app.retrieval.exact import ExactDetector
        from app.retrieval.hybrid import HybridRetriever

        hybrid_retriever = HybridRetriever(
            client,
            collection=collections[production_key],
            embedder=MultilingualE5Embedder(model_name=production_model_id),
            spec=MODEL_CATALOG[production_key],
            sparse_encoder=hybrid_sparse,
            detector=ExactDetector.from_index(client, collections[production_key]),
            expander=expander,
        )

    variants = {"none": ["base"], "expanded": ["expanded"], "compare": ["base", "expanded"]}[args.expansion]
    runs: list[tuple[str, str]] = [(key, variant) for key in model_keys for variant in variants]
    if include_hybrid:
        runs.append(("hybrid", "base"))

    results: dict[tuple[str, str], dict[str, list]] = {}
    summaries: dict[tuple[str, str], tuple[float, float, float]] = {}
    retriever_cache: dict[str, Retriever] = {}
    for key, variant in runs:
        hits_by_q = {}
        for q in questions:
            if key == "hybrid":
                hits_by_q[q["id"]] = hybrid_retriever.search(q["question"], top_k=args.top_k)
            else:
                if key not in retriever_cache:
                    spec = MODEL_CATALOG[key]
                    retriever_cache[key] = Retriever(
                        client, collection=collections[key],
                        embedder=MultilingualE5Embedder(model_name=spec.model_id), spec=spec,
                    )
                query = expander.expand(q["question"]) if variant == "expanded" else q["question"]
                hits_by_q[q["id"]] = retriever_cache[key].search(query, top_k=args.top_k)
        results[(key, variant)] = hits_by_q
        rows = [_metrics_for(hits_by_q[q["id"]], set(q["expected"]), args.top_k) for q in questions]
        summaries[(key, variant)] = (
            sum(r[0] for r in rows) / len(rows),
            sum(r[1] for r in rows) / len(rows),
            sum(r[2] for r in rows) / len(rows),
        )

    exact_smoke: list[tuple[str, list]] = []
    if include_hybrid:
        for probe in ("QS 2:183", "Al-Baqarah 183", "Surah 5 ayat 6", "QS. 5.6", "HR Bukhari 5", "Bukhari 1"):
            hits = hybrid_retriever.search(probe, top_k=5)
            exact_smoke.append((probe, [h for h in hits if h.rank == 0]))

    _print_terminal(runs, summaries, questions, results)

    report = args.report or (
        PROJECT_ROOT / "evaluation" / "reports" / f"{date.today().isoformat()}-{'-'.join(model_keys)}-{args.mode}-{args.expansion}.md"
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    _write_report(report, runs, summaries, questions, results, args.top_k, args.expansion, exact_smoke)
    print(f"\nreport written: {report}")

    if include_hybrid:
        csv_rows = []
        for (key, variant), (r5, r10, mrr) in summaries.items():
            label = _run_label(key, variant)
            csv_rows += [
                ["metrics", f"{label} recall@5", f"{r5:.3f}"],
                ["metrics", f"{label} recall@10", f"{r10:.3f}"],
                ["metrics", f"{label} MRR@5", f"{mrr:.3f}"],
            ]
        csv_path = PROJECT_ROOT / "evaluation" / "results" / f"{date.today().isoformat()}-hybrid-ab-summary.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["section", "label", "value"])
            writer.writerows(csv_rows)
        print(f"A/B summary written: {csv_path}")

    return 0
```

Keep the unchanged parts of `main()` (argparse setup for `--questions`, `--synonyms`, `--config`, `--qdrant-config`, `--models`, `--top-k`, plus `PROJECT_ROOT`/`qdrant_cfg` loading) exactly as they are. Verify the existing imports still cover `Indexer`, `Retriever`, `MultilingualE5Embedder`, `MODEL_CATALOG`, `SynonymExpander`, `EXPECTED_TOTAL`, `_build_collection`, `_collect_source_ids`, `_metrics_for`, `_first_hit_rank`, `_snip`, `_esc`, `date` — add `import csv` and `from datetime import date` if not already present.

- [ ] **Step 3: Run the fast test suite**

Run: `uv run pytest -m "not slow" -q`
Expected: PASS — all existing tests still green (no CLI unit tests; `--help` smoke below).

- [ ] **Step 4: CLI smoke**

Run: `uv run python scripts/evaluate_retrieval.py --help`
Expected: usage printed including `--mode {dense,hybrid,both}` and `--expansion`.

Run: `uv run python scripts/evaluate_retrieval.py --mode bogus`
Expected: exit code 2 with "invalid choice: 'bogus'".

- [ ] **Step 5: Commit**

```bash
git add scripts/evaluate_retrieval.py
git commit -m "feat: A/B evaluation modes for dense vs hybrid retrieval"
```

---

### Task 8: Migrate production, run A/B evaluation, write week 4 report

**Files:**
- Create: `docs/superpowers/reports/2026-08-14-week4-hybrid-retrieval-report.md`
- (Generated): `evaluation/reports/2026-08-14-e5-base-both-compare.md`, `evaluation/results/2026-08-14-hybrid-ab-summary.csv`

**Interfaces:**
- Consumes: everything from Tasks 1–7.
- Produces: migrated production collection (named vectors, 19,749 points), A/B eval artifacts, week 4 report document.

- [ ] **Step 1: Ensure Qdrant is up**

Run: `docker ps --format "{{.Names}} {{.Status}}"`
Expected: a qdrant container listed and healthy. If not, start it (`docker start <name>`).

- [ ] **Step 2: Run the full test suite**

Run: `uv run pytest -q`
Expected: PASS — including all Qdrant-gated tests (migration, hybrid integration, indexer roundtrip, retriever roundtrip). The BM25 smoke may download the model once.

- [ ] **Step 3: Migrate the production collection**

Run: `uv run python scripts/migrate_collection.py`
Expected: `migrated islamic-sources: total=19749 dense=True sparse=True` (first run downloads the BM25 model, adds ~1–2 min).

- [ ] **Step 4: Verify idempotency guard**

Run: `uv run python scripts/migrate_collection.py`
Expected: exit code 1 with `error: collection islamic-sources already has named vectors; pass force=True to re-migrate`.

- [ ] **Step 5: Run the A/B evaluation**

Run (PowerShell):

```powershell
$env:PYTHONIOENCODING="utf-8"; uv run python scripts/evaluate_retrieval.py --models e5-base --mode both --expansion compare --top-k 10
```

Expected: terminal summary with 3 rows (`e5-base (base)`, `e5-base (expanded)`, `hybrid (BM25+RRF)`); exact smoke section shows rank-0 hits for the QS probes; report + CSV written.

Verify the exact smoke output: "QS 2:183", "Al-Baqarah 183", "Surah 5 ayat 6", "QS. 5.6" must each show `quran:2:183` / `quran:5:6` rank-0 hits; "HR Bukhari 5" and "Bukhari 1" should show bukhari rank-0 hits. If the bukhari probes show no rank-0 hits, apply the Task 6 runtime fallback (`models.MatchAny(any=[[str(number)]])`), re-run the failed tests (`uv run pytest tests/test_hybrid.py -v`), commit the fix, then re-run this step.

- [ ] **Step 6: Confirm the dense CSV exporter still works**

Run: `uv run python scripts/export_eval_csv.py --models e5-base`
Expected: writes `evaluation/results/{today}-e5-base-hits.csv` + `-summary.csv` without errors (dense path on the migrated collection).

- [ ] **Step 7: Write the week 4 report**

Create `docs/superpowers/reports/2026-08-14-week4-hybrid-retrieval-report.md` following the week3 report style, containing:

- Context: completing pedoman §18–20 retrieval deliverables (exact + BM25 + vector + source balancing + RRF fusion) that week 3 deferred for the mentor's eval request.
- Migration summary: procedure (scroll → recreate named schema → re-upsert dense → `update_vectors` sparse), runtime, final counts (19,749), no dense re-embedding.
- A/B results table: paste the actual `Summary (A/B)` numbers (e5-base base vs expanded vs hybrid) and the week3 baseline (recall@5 0.253, recall@10 0.273, MRR@5 0.261) for comparison. Note honestly whether hybrid improved or not, with per-question observations (e.g. which question IDs changed).
- Exact-reference smoke table (probe → hits found).
- Artifacts list: report md, A/B CSV, migration script.
- No LLM used — all text from source truth.
- Next steps: pedoman W5 context (conversation state, follow-up resolver, standalone question generator).

- [ ] **Step 8: Commit**

```bash
git add docs/superpowers/reports/2026-08-14-week4-hybrid-retrieval-report.md evaluation/reports/2026-08-14-e5-base-both-compare.md evaluation/results/2026-08-14-hybrid-ab-summary.csv
git commit -m "docs: week4 hybrid retrieval report with A/B evaluation results"
```

- [ ] **Step 9: Final verification**

Run: `uv run pytest -m "not slow" -q` then `git status`
Expected: all green; working tree contains only the intentionally uncommitted moved week1-2 report (if still pending) or is clean.

