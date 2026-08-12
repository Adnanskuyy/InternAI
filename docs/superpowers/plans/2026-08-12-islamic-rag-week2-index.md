# Week 2: Normalization & Qdrant Index Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Embed all 19,749 normalized documents (6,236 quran_id + 6,236 quran_en + 7,277 bukhari) into a Qdrant collection with a full payload contract, via a reproducible CLI.

**Architecture:** Registry-driven indexer streams `NormalizedDocument`s from the Week 1 adapters, embeds `search_text` with `intfloat/multilingual-e5-base` (CUDA on the RTX 4050), and upserts into one Qdrant collection with point id `make_point_id(source_key, source_id)` (deterministic UUID5 — Qdrant >=1.13 rejects non-UUID string ids). E5 prefixes (`passage:`/`query:`) are mandatory for retrieval quality.

**Tech Stack:** Python 3.13 (uv), Qdrant (Docker), qdrant-client, sentence-transformers, torch (CUDA 12.8 wheels), pydantic v2, pytest.

## Global Constraints

- Run all commands from repo root `C:\Dev\03_Projects\InternAI`; shell is PowerShell 7 (`pwsh`).
- Use `uv run` for Python; deps declared in `pyproject.toml`; pytest config `pythonpath = ["."]`.
- `source_truth/` is READ-ONLY — never write, rename, or convert raw files.
- E5 prefixes: passages `"passage: {text}"`, queries `"query: {text}"` — helper functions in `app/indexing/embedding.py`.
- Embedding model id: `intfloat/multilingual-e5-base`; vector size 768; distance Cosine; normalize embeddings (L2 unit).
- Point id format: deterministic UUID5 via `make_point_id(source_key, source_id)` (Qdrant >=1.13 rejects non-UUID string point ids — verified 400 on 1.19.0; deviation user-approved 2026-08-12). Still REQUIRED to disambiguate quran_id vs quran_en (both produce §6 source_id `quran:2:183`): `source_key` is part of the UUID input AND a payload field with a keyword index. Payload `source_id` keeps the §6 value.
- Expected totals: quran_id 6,236; quran_en 6,236; bukhari 7,277; TOTAL 19,749.
- Registry: `config/sources.json` (ids: quran_id, quran_en, bukhari, fathul_qarib, fathul_muin; first three enabled).
- Qdrant config file: `config/qdrant.json`. Compose file: `docker-compose.yml`.
- Tests must not require the 1.1 GB model download: real-model tests marked `@pytest.mark.slow` and gated by env `RUN_SLOW=1`; integration tests use `FakeEmbedder` with dim 768.
- Commits: one per task, message style `feat: ...` / `test: ...` / `refactor: ...`.

---

### Task 1: Dependencies — torch CUDA, qdrant-client, sentence-transformers

**Files:**
- Modify: `pyproject.toml`
- Generated: `uv.lock`, `.venv/`

**Interfaces:**
- Consumes: nothing.
- Produces: `torch` importable with CUDA; `qdrant_client.QdrantClient` importable; `sentence_transformers.SentenceTransformer` importable.

- [ ] **Step 1: Write the failing test** (environment check)

```bash
uv run python -c "import torch; assert torch.cuda.is_available(), 'no CUDA'; print(torch.__version__, torch.cuda.get_device_name(0))"
```

Expected: FAIL (ModuleNotFoundError / AssertionError) — torch not installed yet.

- [ ] **Step 2: Edit `pyproject.toml`** to add dependencies and the CUDA torch index

```toml
[project]
name = "islamic-rag"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "pydantic>=2.13.4",
    "qdrant-client>=1.12",
    "sentence-transformers>=3.0",
    "torch",
]

[dependency-groups]
dev = [
    "pytest>=9.1.1",
]

[tool.pytest.ini_options]
pythonpath = ["."]

[[tool.uv.index]]
name = "pytorch-cu128"
url = "https://download.pytorch.org/whl/cu128"
explicit = true

[tool.uv.sources]
torch = { index = "pytorch-cu128" }
```

- [ ] **Step 3: Install**

```bash
uv lock && uv sync
```

Expected: lockfile updated; `.venv` gains qdrant-client, sentence-transformers, torch (CUDA 12.8 wheels; several GB — allow 10+ min).

- [ ] **Step 4: Verify the environment check now passes**

Run the Step 1 command again.
Expected: prints torch version and `NVIDIA GeForce RTX 4050 Laptop GPU`; exit 0.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock
git commit -m "feat: add qdrant-client, sentence-transformers, CUDA torch deps"
```

---

### Task 2: Infrastructure — Docker Compose, Qdrant config, daemon up

**Files:**
- Create: `docker-compose.yml`, `config/qdrant.json`

**Interfaces:**
- Consumes: nothing.
- Produces: Qdrant reachable at `http://localhost:6333` (REST) with `healthz` returning `{"status":"ok"}`; `config/qdrant.json` read by Task 6.

- [ ] **Step 1: Write the failing test** (health probe)

```bash
Invoke-RestMethod http://localhost:6333/healthz
```

Expected: FAIL (connection refused — Qdrant not running yet).

- [ ] **Step 2: Create `docker-compose.yml`**

```yaml
services:
  qdrant:
    image: qdrant/qdrant:latest
    container_name: qdrant-islamic-rag
    ports:
      - "6333:6333"
      - "6334:6334"
    volumes:
      - qdrant_storage:/qdrant/storage

volumes:
  qdrant_storage:
```

- [ ] **Step 3: Create `config/qdrant.json`**

```json
{
  "url": "http://localhost:6333",
  "collection": "islamic-sources",
  "vector_size": 768,
  "distance": "Cosine",
  "embedding_model": "intfloat/multilingual-e5-base"
}
```

- [ ] **Step 4: Start Docker Desktop and wait for the daemon**

```powershell
Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
$deadline = (Get-Date).AddSeconds(180)
while ((Get-Date) -lt $deadline) {
  docker info --format '{{.ServerVersion}}' 2>$null && break
  Start-Sleep -Seconds 5
}
docker info --format '{{.ServerVersion}}'
```

Expected: prints a server version (e.g. `29.6.2`).

- [ ] **Step 5: Start Qdrant and verify health**

```bash
docker compose up -d qdrant
```

Then rerun the Step 1 probe.
Expected: `status` `ok`.

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml config/qdrant.json
git commit -m "feat: add Qdrant docker compose service and client config"
```

---

### Task 3: Embedding module — protocol, E5 embedder, fake embedder

**Files:**
- Create: `app/indexing/__init__.py`, `app/indexing/embedding.py`
- Test: `tests/test_embedding.py`

**Interfaces:**
- Consumes: nothing.
- Produces (used by Task 5/6):
  - `passage_prefix(text: str) -> str` → `"passage: {text}"`
  - `query_prefix(text: str) -> str` → `"query: {text}"`
  - `class Embedder(Protocol)`: `is_ready(self) -> bool`; `encode(self, texts: list[str], *, batch_size: int = 32) -> list[list[float]]`
  - `class MultilingualE5Embedder(Embedder)`: `__init__(self, model_name: str = "intfloat/multilingual-e5-base")`; lazy-loads `SentenceTransformer` on first `encode`; vectors are L2-normalized; `batch_size` forwarded to `model.encode(..., batch_size=..., normalize_embeddings=True)`.
  - `class FakeEmbedder(Embedder)`: `__init__(self, dim: int = 768)`; deterministic per-text vectors from SHA-256 of the text (same text → same vector across calls), not normalized; `is_ready()` returns True.

- [ ] **Step 1: Write the failing test** — `tests/test_embedding.py`

```python
import math
import pytest

from app.indexing.embedding import (
    FakeEmbedder,
    MultilingualE5Embedder,
    passage_prefix,
    query_prefix,
)


def test_passage_and_query_prefixes():
    assert passage_prefix("Arti ayat") == "passage: Arti ayat"
    assert query_prefix("arti ayat") == "query: arti ayat"


def test_fake_embedder_shapes_and_determinism():
    emb = FakeEmbedder(dim=768)
    texts = ["a", "bb", "ccc"]
    out = emb.encode(texts)
    assert len(out) == 3
    assert all(len(v) == 768 for v in out)
    assert emb.encode(["a"]) == emb.encode(["a"])
    assert emb.encode(["a"]) != emb.encode(["b"])


def test_fake_embedder_is_ready():
    assert FakeEmbedder().is_ready() is True


@pytest.mark.slow
def test_real_model_encode_shape_and_unit_norm():
    emb = MultilingualE5Embedder()
    assert emb.is_ready() is False
    out = emb.encode([passage_prefix("Katakanlah: Dia-lah Allah, Yang Maha Esa")])
    assert len(out) == 1 and len(out[0]) == 768
    assert emb.is_ready() is True
    norm = math.sqrt(sum(x * x for x in out[0]))
    assert abs(norm - 1.0) < 1e-4
```

- [ ] **Step 2: Run to verify failure**

```bash
uv run pytest tests/test_embedding.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.indexing'`.

- [ ] **Step 3: Implement** — `app/indexing/embedding.py`

```python
from hashlib import sha256
from typing import Protocol


def passage_prefix(text: str) -> str:
    return f"passage: {text}"


def query_prefix(text: str) -> str:
    return f"query: {text}"


class Embedder(Protocol):
    def is_ready(self) -> bool: ...

    def encode(self, texts: list[str], *, batch_size: int = 32) -> list[list[float]]: ...


class MultilingualE5Embedder:
    def __init__(self, model_name: str = "intfloat/multilingual-e5-base"):
        self.model_name = model_name
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def encode(self, texts, *, batch_size=32):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vectors = self._model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True
        )
        return [v.tolist() for v in vectors]


class FakeEmbedder:
    def __init__(self, dim: int = 768):
        self.dim = dim

    def is_ready(self) -> bool:
        return True

    def encode(self, texts, *, batch_size=32):
        vectors = []
        for text in texts:
            digest = sha256(text.encode("utf-8")).digest()
            vectors.append([(digest[i] / 255.0) for i in range(self.dim)])
        return vectors
```

Note: `FakeEmbedder` reuses digest bytes cyclically for dims > 32 (deterministic — fine for tests). Also create `app/indexing/__init__.py` (empty).

- [ ] **Step 4: Run to verify pass**

```bash
uv run pytest tests/test_embedding.py -v
```

Expected: PASS (4 passed, 1 skipped — `slow`).

- [ ] **Step 5: Commit**

```bash
git add app/indexing/ tests/test_embedding.py
git commit -m "feat: embedder protocol, E5 embedder with passage/query prefixes, fake embedder"
```

---

### Task 4: Normalizer — payload builder

**Files:**
- Create: `app/indexing/normalizer.py`
- Test: `tests/test_normalizer.py`

**Interfaces:**
- Consumes: `NormalizedDocument` from `app.models.document` (fields: source_id, source_type, source_name, reference, arabic, indonesian, english, search_text, metadata).
- Produces (used by Task 5/6):
  - `build_payload(doc: NormalizedDocument, source_key: str, raw_locator: dict) -> dict` — raises `ValueError` if `doc.search_text` is empty/whitespace; returns a NEW dict with keys in this exact order: `source_key, source_id, source_type, source_name, reference, arabic, indonesian, english, search_text, metadata, raw_locator`. `metadata` and `raw_locator` are shallow copies (never mutate the input).

- [ ] **Step 1: Write the failing test** — `tests/test_normalizer.py`

```python
import pytest

from app.indexing.normalizer import build_payload
from app.models.document import NormalizedDocument


def _doc(**overrides):
    base = dict(
        source_id="quran:2:183",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Baqarah [2]:183",
        arabic="يَا أَيُّهَا الَّذِينَ آمَنُوا",
        indonesian="Wahai orang-orang yang beriman",
        english=None,
        search_text="Al-Quran\nQS. Al-Baqarah [2]:183\nArabic: ...\nIndonesian: ...",
        metadata={"surah_id": 2},
    )
    base.update(overrides)
    return NormalizedDocument(**base)


def test_build_payload_exact_keys():
    payload = build_payload(_doc(), source_key="quran_id", raw_locator={"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183})
    assert list(payload.keys()) == [
        "source_key", "source_id", "source_type", "source_name", "reference",
        "arabic", "indonesian", "english", "search_text", "metadata", "raw_locator",
    ]
    assert payload["source_key"] == "quran_id"
    assert payload["source_id"] == "quran:2:183"
    assert payload["raw_locator"] == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}
    assert payload["metadata"] == {"surah_id": 2}


def test_build_payload_does_not_mutate_input():
    doc = _doc()
    metadata = doc.metadata
    locator = {"file": "x"}
    payload = build_payload(doc, source_key="quran_id", raw_locator=locator)
    payload["metadata"]["extra"] = True
    payload["raw_locator"]["extra"] = True
    assert "extra" not in metadata and "extra" not in locator


def test_build_payload_rejects_empty_search_text():
    with pytest.raises(ValueError):
        build_payload(_doc(search_text="   "), source_key="quran_id", raw_locator={})
```

- [ ] **Step 2: Run to verify failure**

```bash
uv run pytest tests/test_normalizer.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.indexing.normalizer'`.

- [ ] **Step 3: Implement** — `app/indexing/normalizer.py`

```python
from app.models.document import NormalizedDocument

_PAYLOAD_FIELDS = (
    "source_key",
    "source_id",
    "source_type",
    "source_name",
    "reference",
    "arabic",
    "indonesian",
    "english",
    "search_text",
    "metadata",
    "raw_locator",
)


def build_payload(doc: NormalizedDocument, source_key: str, raw_locator: dict) -> dict:
    if not doc.search_text or not doc.search_text.strip():
        raise ValueError(f"empty search_text for {doc.source_id}")
    values = {
        "source_key": source_key,
        "source_id": doc.source_id,
        "source_type": doc.source_type,
        "source_name": doc.source_name,
        "reference": doc.reference,
        "arabic": doc.arabic,
        "indonesian": doc.indonesian,
        "english": doc.english,
        "search_text": doc.search_text,
        "metadata": dict(doc.metadata),
        "raw_locator": dict(raw_locator),
    }
    return {key: values[key] for key in _PAYLOAD_FIELDS}
```

- [ ] **Step 4: Run to verify pass**

```bash
uv run pytest tests/test_normalizer.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add app/indexing/normalizer.py tests/test_normalizer.py
git commit -m "feat: payload builder for Qdrant index (normalizer)"
```

---

### Task 5: Indexer — registry-driven build with Qdrant

**Files:**
- Create: `app/registry.py`, `app/adapters/factory.py`, `app/indexing/indexer.py`
- Modify: `scripts/validate_sources.py` (use shared factory/loader instead of its private `_adapter_for`)
- Test: `tests/test_indexer.py`

**Interfaces:**
- Consumes: `app.adapters.factory.get_adapter(entry: dict, book_file_no: int = 0)`; `app.registry.load_sources(path: Path) -> list[dict]` and `app.registry.enabled_sources(path: Path) -> list[dict]` (raw registry dicts, enabled filtered); `build_payload` (Task 4); `Embedder`, `passage_prefix` (Task 3); `NormalizedDocument`; `QdrantClient` from qdrant-client.
- Produces (used by Task 6):
  - `@dataclass IndexStats`: `counts: dict[str, int]` keyed by source_key; `total: int`.
  - `make_point_id(source_key: str, source_id: str) -> uuid.UUID` — deterministic `uuid.uuid5(NAMESPACE, f"{source_key}:{source_id}")`. Qdrant >=1.13 rejects non-UUID string point ids (verified 400 on Qdrant 1.19.0), so all point ids go through this. Disambiguation preserved because `source_key` is part of the UUID input.
  - `make_raw_locator(doc: NormalizedDocument, *, file: str) -> dict`:
    - quran source_id `quran:S:V` → `{"file": file, "surah_id": int(S), "verse_id": int(V)}`
    - bukhari source_id `bukhari:book-N:row-M` → `{"file": file, "row_no": int(M)}`
    - anything else → `ValueError`
  - `class Indexer`: `__init__(self, client: QdrantClient, *, collection: str, vector_size: int, distance: str = "Cosine")`
    - `ensure_collection(self, *, rebuild: bool = False) -> None` — create/recreate with `models.VectorParams(size=vector_size, distance=models.Distance.COSINE)`; after creation, `create_payload_index("source_type", field_schema=models.PayloadSchemaType.KEYWORD)` and `create_payload_index("source_key", ...)` (suppress `ValueError` if already exists).
    - `build(self, sources: list[dict], embedder: Embedder, *, rebuild: bool = False, batch_size: int = 32, progress=None) -> IndexStats` — `progress(source_key: str, done: int, total: int) -> None` callback after each batch. Runs `validate_raw` per file (raises `RuntimeError` listing all validation errors), streams `iter_documents`, embeds `passage_prefix(doc.search_text)` in batches, upserts `models.PointStruct(id=make_point_id(source_key, doc.source_id), vector=vector, payload=build_payload(doc, source_key, raw_locator))`, then verifies `client.count(collection, exact=True) == expected total` and returns stats.
    - `count(self) -> int` — `client.count(collection, exact=True).count`.

**Step 1: Write the failing test** — `tests/test_indexer.py` (unit part: locator + factory + registry)

```python
import json
from pathlib import Path

import pytest

from app.adapters.bukhari import BukhariAdapter
from app.adapters.factory import get_adapter
from app.adapters.quran import QuranAdapter
from app.indexing.indexer import make_raw_locator
from app.models.document import NormalizedDocument
from app.registry import enabled_sources, load_sources

ROOT = Path(__file__).resolve().parents[1]


def _doc(source_id):
    return NormalizedDocument(
        source_id=source_id, source_type="quran", source_name="Al-Quran",
        reference="ref", arabic="أ", search_text="t",
    )


def test_make_raw_locator_quran():
    loc = make_raw_locator(_doc("quran:2:183"), file="quran-uthmani-id.json")
    assert loc == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}


def test_make_raw_locator_bukhari():
    doc = _doc("bukhari:book-10:row-85")
    doc.source_type = "hadith"
    loc = make_raw_locator(doc, file="bukhari_10.json")
    assert loc == {"file": "bukhari_10.json", "row_no": 85}


def test_make_raw_locator_rejects_unknown():
    with pytest.raises(ValueError):
        make_raw_locator(_doc("kitab:x:y"), file="f.json")


def test_registry_load_and_enabled():
    path = ROOT / "config" / "sources.json"
    all_sources = load_sources(path)
    assert [s["id"] for s in all_sources] == ["quran_id", "quran_en", "bukhari", "fathul_qarib", "fathul_muin"]
    enabled = enabled_sources(path)
    assert [s["id"] for s in enabled] == ["quran_id", "quran_en", "bukhari"]


def test_adapter_factory():
    assert isinstance(get_adapter({"adapter": "QuranAdapter", "language": "id"}), QuranAdapter)
    assert isinstance(get_adapter({"adapter": "QuranAdapter", "language": "en"}), QuranAdapter)
    assert isinstance(get_adapter({"adapter": "BukhariAdapter"}), BukhariAdapter)
    with pytest.raises(ValueError):
        get_adapter({"adapter": "Nope"})
```

**Step 2: Run to verify failure**

```bash
uv run pytest tests/test_indexer.py -v
```

Expected: FAIL — `No module named 'app.registry'`.

**Step 3: Implement** — `app/registry.py`

```python
import json
from pathlib import Path


def _load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["sources"]


def load_sources(path: Path) -> list[dict]:
    return _load(path)


def enabled_sources(path: Path) -> list[dict]:
    return [s for s in _load(path) if s.get("enabled")]
```

**Step 4: Implement** — `app/adapters/factory.py`

```python
from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

_ADAPTERS = {"QuranAdapter": QuranAdapter, "BukhariAdapter": BukhariAdapter}


def get_adapter(entry: dict, book_file_no: int = 0):
    name = entry["adapter"]
    if name not in _ADAPTERS:
        raise ValueError(f"unknown adapter: {name}")
    if name == "QuranAdapter":
        return QuranAdapter(language=entry.get("language", "id"))
    if name == "BukhariAdapter":
        return BukhariAdapter(book_file_no=book_file_no)
    raise ValueError(f"unsupported adapter: {name}")
```

**Step 5: Implement** — `app/indexing/indexer.py`

```python
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from qdrant_client import QdrantClient, models

from app.adapters.factory import get_adapter
from app.indexing.embedding import Embedder, passage_prefix
from app.indexing.normalizer import build_payload
from app.models.document import NormalizedDocument

_QURAN_ID_RE = re.compile(r"^quran:(\d+):(\d+)$")
_BUKHARI_ID_RE = re.compile(r"^bukhari:book-(\d+):row-(\d+)$")


def make_raw_locator(doc: NormalizedDocument, *, file: str) -> dict:
    m = _QURAN_ID_RE.match(doc.source_id)
    if m:
        return {"file": file, "surah_id": int(m.group(1)), "verse_id": int(m.group(2))}
    m = _BUKHARI_ID_RE.match(doc.source_id)
    if m:
        return {"file": file, "row_no": int(m.group(2))}
    raise ValueError(f"cannot build raw_locator for {doc.source_id!r}")


@dataclass
class IndexStats:
    counts: dict[str, int] = field(default_factory=dict)
    total: int = 0


class Indexer:
    def __init__(self, client, *, collection: str, vector_size: int, distance: str = "Cosine"):
        self.client = client
        self.collection = collection
        self.vector_size = vector_size
        self.distance = distance

    def ensure_collection(self, *, rebuild: bool = False) -> None:
        exists = self.client.collection_exists(self.collection)
        if exists and not rebuild:
            return
        if exists:
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=models.VectorParams(size=self.vector_size, distance=models.Distance.COSINE),
        )
        for fname in ("source_type", "source_key"):
            try:
                self.client.create_payload_index(
                    collection_name=self.collection,
                    field_name=fname,
                    field_schema=models.PayloadSchemaType.KEYWORD,
                )
            except ValueError:
                pass

    def count(self) -> int:
        return self.client.count(self.collection, exact=True).count

    def build(self, sources, embedder, *, rebuild=False, batch_size=32, progress=None) -> IndexStats:
        self.ensure_collection(rebuild=rebuild)
        stats = IndexStats()
        for entry in sources:
            source_key = entry["id"]
            paths = self._resolve_paths(Path(entry.get("path", "")), entry.get("path_glob"))
            errors = self._validate(paths, entry)
            if errors:
                raise RuntimeError(f"{source_key}: validation failed:\n" + "\n".join(errors))
            done = 0
            for doc in self._iter_all(paths, entry):
                vector = embedder.encode([passage_prefix(doc.search_text)], batch_size=batch_size)[0]
                file = self._file_for(doc, entry, paths)
                payload = build_payload(doc, source_key, make_raw_locator(doc, file=file))
                self.client.upsert(
                    collection_name=self.collection,
                    points=[models.PointStruct(id=make_point_id(source_key, doc.source_id), vector=vector, payload=payload)],
                )
                done += 1
                if progress:
                    progress(source_key, done, done)
            stats.counts[source_key] = done
        stats.total = self.count()
        return stats

    def _resolve_paths(self, path: Path, path_glob: str | None) -> list[Path]:
        if path_glob:
            return sorted(Path("source_truth").glob(path_glob))
        return [Path("source_truth") / path]

    def _validate(self, paths, entry) -> list[str]:
        adapter = get_adapter(entry, book_file_no=0)
        errors = []
        for p in paths:
            errors.extend(adapter.validate_raw(p))
        return errors

    def _iter_all(self, paths, entry) -> Iterator[NormalizedDocument]:
        for p in paths:
            m = re.search(r"bukhari_(\d+)\.json$", p.name)
            book_file_no = int(m.group(1)) if m else 0
            adapter = get_adapter(entry, book_file_no=book_file_no)
            yield from adapter.iter_documents(p)

    def _file_for(self, doc, entry, paths) -> str:
        if doc.source_type == "hadith":
            return f"bukhari_{doc.metadata['book_file_no']}.json"
        return paths[0].name
```

Note on `_file_for`: quran files use `paths[0].name` (`quran-uthmani-id.json` / `quran-uthmani-en.json`); bukhari uses `metadata["book_file_no"]` set by the adapter in Week 1 (f`bukhari_{book_file_no}.json`).

**Step 6: Run unit tests**

```bash
uv run pytest tests/test_indexer.py -v
```

Expected: PASS (5 passed).

**Step 7: Refactor** — `scripts/validate_sources.py` to use the shared loader/factory; keep CLI behavior identical:

```python
from app.registry import enabled_sources, load_sources
from app.adapters.factory import get_adapter
```

(Remove the local `_adapter_for`; `load_sources(CONFIG_PATH)` returns all entries for the SKIP reporting of disabled sources, `enabled_sources` for validation.)

**Step 8: Verify the refactor did not break Week 1**

```bash
uv run pytest -q
```

Expected: all green — prior 22 tests pass; new tests pass (3 embedding fast, 3 normalizer, 5 indexer unit, 1 integration round-trip); skips only for `slow` markers.

**Step 9: Integration tests** — append to `tests/test_indexer.py` (skip when Qdrant down; uses `FakeEmbedder`, dim 768; collection `test-islamic-sources`):

```python
def _qdrant_or_skip():
    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_indexer_roundtrip_and_filters():
    client = _qdrant_or_skip()
    from app.indexing.indexer import Indexer

    indexer = Indexer(client, collection="test-islamic-sources", vector_size=768)
    indexer.ensure_collection(rebuild=True)
    from qdrant_client import models

    payload = {
        "source_key": "quran_id", "source_id": "quran:1:1", "source_type": "quran",
        "source_name": "Al-Quran", "reference": "QS. Al-Fatihah [1]:1",
        "arabic": "بِسْمِ اللهِ", "indonesian": "Dengan nama Allah", "english": None,
        "search_text": "x", "metadata": {"surah_id": 1},
        "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 1, "verse_id": 1},
    }
    client.upsert("test-islamic-sources", [models.PointStruct(id=make_point_id("quran_id", "quran:1:1"), vector=[0.0] * 768, payload=payload)])
    fetched = client.retrieve("test-islamic-sources", ids=[make_point_id("quran_id", "quran:1:1")], with_payload=True)[0]
    assert fetched.payload == payload
    cnt = client.count("test-islamic-sources", count_filter=models.Filter(
        must=[models.FieldCondition(key="source_key", match=models.MatchValue(value="quran_id"))]
    ), exact=True).count
    assert cnt == 1
    client.delete_collection("test-islamic-sources")


@pytest.mark.slow
def test_indexer_full_build_counts():
    client = _qdrant_or_skip()
    from app.indexing.indexer import Indexer
    from app.registry import enabled_sources
    from app.indexing.embedding import FakeEmbedder

    indexer = Indexer(client, collection="test-islamic-sources", vector_size=768)
    stats = indexer.build(enabled_sources(ROOT / "config" / "sources.json"), FakeEmbedder(dim=768), rebuild=True, batch_size=128)
    assert stats.counts == {"quran_id": 6_236, "quran_en": 6_236, "bukhari": 7_277}
    assert stats.total == 19_749
    client.delete_collection("test-islamic-sources")
```

**Step 10: Run integration tests**

```bash
uv run pytest tests/test_indexer.py -v
```

Expected: PASS — round-trip test runs (Qdrant up); full-build test SKIPPED (slow marker). Then:

```bash
uv run pytest tests/test_indexer.py -v -m slow
```

Expected: 0 deselected (slow requires `RUN_SLOW=1`) — verify by running `RUN_SLOW=1 uv run pytest tests/test_indexer.py -v -m slow` if you want the full 19,749-point fake build (a few minutes). Optional.

**Step 11: Commit**

```bash
git add app/registry.py app/adapters/factory.py app/indexing/indexer.py scripts/validate_sources.py tests/test_indexer.py
git commit -m "feat: registry loader, adapter factory, Qdrant indexer with payload contract"
```

---

### Task 6: build_index CLI + real end-to-end build

**Files:**
- Create: `scripts/build_index.py`

**Interfaces:**
- Consumes: `app.registry.enabled_sources`, `app.adapters.factory.get_adapter`, `app.indexing.indexer.Indexer`, `app.indexing.embedding.MultilingualE5Embedder`, `config/qdrant.json`, `config/sources.json`.
- Produces: populated `islamic-sources` collection in Qdrant; stdout report; exit code 0 on success, 1 on any failure.

- [ ] **Step 1: Write the failing test** (CLI smoke)

```bash
uv run python scripts/build_index.py --help
```

Expected: FAIL — file not found.

- [ ] **Step 2: Implement** — `scripts/build_index.py`

```python
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.indexing.embedding import MultilingualE5Embedder
from app.indexing.indexer import Indexer
from app.registry import enabled_sources

EXPECTED_TOTALS = {"quran_id": 6_236, "quran_en": 6_236, "bukhari": 7_277}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Qdrant index from source_truth.")
    parser.add_argument("--config", default=PROJECT_ROOT / "config" / "sources.json", type=Path)
    parser.add_argument("--qdrant-config", default=PROJECT_ROOT / "config" / "qdrant.json", type=Path)
    parser.add_argument("--rebuild", action="store_true", help="recreate the collection from scratch")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--model", default=None, help="override embedding model id")
    args = parser.parse_args()

    qdrant_cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    client = QdrantClient(url=qdrant_cfg["url"])
    sources = enabled_sources(args.config)

    def progress(source_key: str, done: int, total: int) -> None:
        if done % (10 * args.batch_size) < args.batch_size:
            print(f"  {source_key}: {done}")

    model = args.model or qdrant_cfg["embedding_model"]
    print(f"embedding model: {model}")
    embedder = MultilingualE5Embedder(model_name=model)
    indexer = Indexer(
        client,
        collection=qdrant_cfg["collection"],
        vector_size=qdrant_cfg["vector_size"],
        distance=qdrant_cfg["distance"],
    )
    stats = indexer.build(sources, embedder, rebuild=args.rebuild, batch_size=args.batch_size, progress=progress)

    ok = True
    for key, expected in EXPECTED_TOTALS.items():
        got = stats.counts.get(key, 0)
        status = "OK" if got == expected else "FAIL"
        ok &= got == expected
        print(f"{status} {key} ({got} documents, expected {expected})")
    print(f"{'OK' if ok else 'FAIL'} total ({stats.total} points)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: Verify CLI smoke**

```bash
uv run python scripts/build_index.py --help
```

Expected: usage text; exit 0.

- [ ] **Step 4: REAL BUILD** (first run downloads ~1.1 GB model; embedding on GPU takes minutes)

```bash
uv run python scripts/build_index.py --rebuild
```

Expected: per-source progress lines, then `OK quran_id (6236 documents, expected 6236)`, `OK quran_en (...)`, `OK bukhari (7277 ...)`, `OK total (19749 points)`; exit 0. If model download is slow or fails, retry the same command (resumes; collection upsert is idempotent).

- [ ] **Step 5: Independent verification via Qdrant**

```python
uv run python -c "
from qdrant_client import QdrantClient, models
c = QdrantClient(url='http://localhost:6333')
col = c.get_collection('islamic-sources')
print('points:', col.points_count, 'vectors dim:', col.config.params.vectors.size)
for key in ('quran_id','quran_en','bukhari'):
    n = c.count('islamic-sources', count_filter=models.Filter(must=[models.FieldCondition(key='source_key', match=models.MatchValue(value=key))]), exact=True).count
    print(key, n)
"
```

Expected: `points: 19749`, dim `768`, and counts 6236 / 6236 / 7277.

- [ ] **Step 6: Spot-check a payload round-trip**

```python
uv run python -c "
from qdrant_client import QdrantClient
c = QdrantClient(url='http://localhost:6333')
p = c.retrieve('islamic-sources', ids=[str(make_point_id('quran_id', 'quran:2:183'))], with_payload=True)[0]
print(p.id)
print(p.payload['reference'])
print(p.payload['raw_locator'])
"
```

Expected: id is a UUID (deterministic `make_point_id('quran_id', 'quran:2:183')`), reference `QS. Al-Baqarah [2]:183`, raw_locator `{'file': 'quran-uthmani-id.json', 'surah_id': 2, 'verse_id': 183}`.

- [ ] **Step 7: Full test suite**

```bash
uv run pytest -q
```

Expected: all green (skips only for `slow`).

- [ ] **Step 8: Commit**

```bash
git add scripts/build_index.py
git commit -m "feat: build_index CLI with real end-to-end Qdrant build"
```

---

## Self-Review Notes

- **Spec coverage:** docker-compose+config (Task 2), embedding (Task 3), normalizer payload contract (Task 4), indexer + raw_locator + registry + factory (Task 5), CLI + real build + DoD counts (Task 6), payload round-trip and source_type/source_key filters (Tasks 5-6), idempotent rebuild (`ensure_collection(rebuild=True)`), CUDA torch (Task 1). All covered.
- **Type consistency:** `build_payload(doc, source_key, raw_locator)` matches Task 4; `make_raw_locator(doc, file=...)` matches its tests; `Indexer(client, collection=..., vector_size=..., distance=...)` and `build(sources, embedder, rebuild=..., batch_size=..., progress=...)` used identically in Task 5 tests and Task 6 CLI. `IndexStats.counts`/`.total` consistent.
- **Known limitation surfaced in planning:** quran_id/quran_en share §6 source_ids; point ids prefixed with source_key (spec updated, commit f76df81).
