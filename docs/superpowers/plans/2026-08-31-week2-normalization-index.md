# Week 2 — Normalization & Index Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Pedoman §29 Week 2: per-language search-text composition (§11 + v1 F3), Quran id/en merge normalizer, embedding client (E5 + BM25 via fastembed), Qdrant indexer (6 named vectors), and `build_index.py` CLI — TDD, ending with a report.

**Architecture:** registry (W1 adapters) → `normalize_sources()` → `IndexedDocument` (merged Quran id/en, per-language fields) → `DenseEncoder`/`SparseEncoder` (fastembed in prod, stubs in tests) → `index_documents()` upserts batches into Qdrant (`islamic-sources-v2`, 6 named vectors) → point/vector count verification. One point per unique `source_id`: **13,513 points** (6,236 merged ayat + 7,277 hadith).

**Tech Stack:** Python 3.13 + uv, pydantic v2, pytest, qdrant-client 1.19.0 (server run by the user at `http://localhost:6333`; fast tests use `:memory:` local mode), fastembed **pinned 0.8.0**. Windows shell — always run Python via `uv run python`; never print raw Arabic to the console (cp1252).

**Spec:** `docs/superpowers/specs/2026-08-31-week2-normalization-index-design.md`

## Global Constraints

- `source_truth/` is **read-only** (Pedoman §3). Never print Arabic to the console.
- One point per unique `source_id`; point id = `uuid5(uuid.NAMESPACE_URL, f"islamic-rag:{source_id}")` (deterministic → idempotent rebuilds).
- Per-language embedded fields (`search_ar/id/en`) contain **only** the raw language text — no names, references, or labels (v1 F3). `search_text` (§11 template) is payload/audit only, never embedded.
- Existing Qdrant collections (`islamic-sources`, `islamic-sources-e5-small`, `scratch-named-vec`) must never be touched; the build targets `islamic-sources-v2`.
- Fast tests never download models or need a server: stub encoders + `QdrantClient(":memory:")`. Real encoders/corpus/server are `@pytest.mark.slow` (`RUN_SLOW=1`).
- Every task ends with: failing test written → minimal impl → tests pass → commit. Run tests with `uv run pytest ...`.

---

### Task 0: Spec + plan docs, 8-week plan amendment

**Files:**
- Create: `docs/superpowers/specs/2026-08-31-week2-normalization-index-design.md` (done)
- Create: `docs/superpowers/plans/2026-08-31-week2-normalization-index.md` (this file)
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (Week 2 verification line)

- [x] **Step 1:** Write the spec (done).
- [x] **Step 2:** Write this plan (done).
- [ ] **Step 3:** Amend the 8-week plan Week 2 block: replace the verification line with
  `**Verification:** index contains 13.513 points (6.236 merged Quran ayat + 7.277 Bukhari) — one point per unique source_id, 6 named vectors (dense+sparse × ar/id/en); dense/sparse vectors match source hashes/fields.` and extend the decision note with: `Schema decision (2026-08-31): Quran id/en docs are merged by source_id into one point carrying both translations (schema A); per-language named vectors ar/id/en implemented now per v1 F3.`

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-08-31-week2-normalization-index-design.md docs/superpowers/plans/2026-08-31-week2-normalization-index.md docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md
git commit -m "docs(w2): week 2 spec + implementation plan"
```

---

### Task 2.0: Week 1 carry-over guards (Quran language, Bukhari extra files, base.py branches)

**Files:**
- Modify: `app/adapters/quran.py`, `app/adapters/bukhari.py`
- Modify: `tests/test_quran_adapter.py`, `tests/test_bukhari_adapter.py`, `tests/test_adapter_base.py`

**Interfaces:**
- `QuranAdapter(language: str)` raises `ValueError` on `language not in {"id","en"}` (constructor — config typos must fail loudly; `validate_raw`'s "never raises" contract is about data errors, unchanged).
- `BukhariAdapter.validate_raw(..., expected_files=N)` errors when `len(files) != N` (missing **and extra** files).

- [ ] **Step 1: Write failing tests** — add to `tests/test_quran_adapter.py`:

```python
import pytest

def test_unknown_language_raises():
    with pytest.raises(ValueError):
        QuranAdapter(language="EN")
```

add to `tests/test_bukhari_adapter.py`:

```python
def test_validate_raw_reports_extra_files(tmp_path):
    (tmp_path / "bukhari_1.json").write_text(
        json.dumps([{"reference": "Sahih al-Bukhari 1", "arabic": "x", "english": "y", "indonesian": "z"}]),
        encoding="utf-8")
    (tmp_path / "bukhari_2.json").write_text("[]", encoding="utf-8")
    errors = BukhariAdapter().validate_raw(tmp_path, expected_files=1)
    assert any("expected 1 files" in e and "found 2" in e for e in errors)
```

add to `tests/test_adapter_base.py`:

```python
def test_load_json_wraps_missing_file_oserror(tmp_path):
    with pytest.raises(RawSourceError):
        load_json(tmp_path / "nope.json")


def test_parse_optional_int_group_returns_str():
    m = re.compile(r"Book\s+(\d+),\s*Hadith\s+(\d+)")
    assert parse_optional(m, "Book 89, Hadith 16", 2) == "16"
```

- [ ] **Step 2:** Run `uv run pytest tests/test_quran_adapter.py tests/test_bukhari_adapter.py tests/test_adapter_base.py -v` → the 3 new tests fail.

- [ ] **Step 3: Minimal impl** — `QuranAdapter.__init__`: `if language not in ("id", "en"): raise ValueError(f"unknown language: {language!r}")`. In `BukhariAdapter.validate_raw`, after globbing, `if expected_files is not None and len(files) != expected_files: errors.append(f"expected {expected_files} files, found {len(files)}")`. (base.py impl already correct — tests only.)

- [ ] **Step 4:** Re-run the three test files → all pass. Then `uv run pytest -v` → full fast suite green.

- [ ] **Step 5: Commit**

```bash
git add app/adapters tests
git commit -m "fix(w2): loud Quran language guard + Bukhari extra-file gate + base.py branch tests"
```

---

### Task 2.1/2.2: Normalizer — `IndexedDocument`, §11 templates, per-language fields, Quran merge

**Files:**
- Create: `app/indexing/normalizer.py`
- Create: `tests/stubs.py` (not used here yet, but Task 2.3/2.4 import it — create in this task to keep one commit per module meaningful; alternatively move to Task 2.3)
- Test: `tests/test_normalizer.py`

**Interfaces:**
- Consumes: `ResolvedSource` list from `app.adapters.registry.load_registry` (W1) — each has `source_id, adapter, path, expected`.
- Produces:
  - `IndexedDocument` (pydantic, fields per spec: `source_id, source_type, source_name, reference, arabic, indonesian, english, search_text, search_ar, search_id, search_en, sources, raw_locator, metadata`).
  - `normalize_sources(resolved: list[ResolvedSource]) -> Iterator[IndexedDocument]` — streams Bukhari/kitab docs straight through; buffers Quran docs by `source_id` and yields one merged doc per ayat after all Quran sources are consumed (config order: `quran_id` before `quran_en`).
  - `compose_search_text(doc: NormalizedDocument) -> str` — §11 templates (Quran uses `metadata["surah_name"]`; Bukhari uses `Sahih al-Bukhari {metadata["primary_reference"]}` falling back to the raw reference when None).

**Merge rules (spec §Quran merge rules):** first doc per `source_id` is the base (id file, config order); counterpart fills `english`; `raw_locator = [base.raw_locator, other.raw_locator]`; `metadata` = base metadata with `metadata["languages"] = sorted([base.metadata["language"], other.metadata["language"]])` and the per-file `language` key removed; conflicting duplicates keep the base value. A never-matched doc is still yielded as-is. `sources` = sorted registry source ids contributing to the doc.

- [ ] **Step 1: Write the failing test** — `tests/test_normalizer.py`

```python
import json
from pathlib import Path

from app.adapters.registry import load_registry
from app.indexing.normalizer import IndexedDocument, normalize_sources

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path: Path) -> Path:
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
        {"id": "fathul_qarib", "type": "kitab", "adapter": "FathulQaribAdapter", "enabled": False},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def _docs(tmp_path):
    return list(normalize_sources(load_registry(_config(tmp_path), ROOT)))


def test_quran_merged_one_doc_per_ayat_with_both_translations(tmp_path):
    docs = _docs(tmp_path)
    quran = [d for d in docs if d.source_type == "quran"]
    assert len(quran) == 3  # 3 unique ayat, not 6
    first = [d for d in quran if d.source_id == "quran:1:1"][0]
    assert first.indonesian is not None and first.english is not None
    assert first.reference == "QS. Al-Fatihah[1]:1"
    assert first.sources == ["quran_en", "quran_id"]
    assert isinstance(first.raw_locator, list)
    assert first.raw_locator[0]["file"] == "quran-fixture-id.json"
    assert first.raw_locator[1]["file"] == "quran-fixture-en.json"
    assert first.metadata["languages"] == ["en", "id"]
    assert "language" not in first.metadata


def test_bukhari_passthrough(tmp_path):
    docs = _docs(tmp_path)
    suffix = [d for d in docs if d.metadata.get("primary_reference") == "690b"][0]
    assert suffix.source_type == "hadith"
    assert suffix.sources == ["bukhari"]
    assert isinstance(suffix.raw_locator, dict)
    assert suffix.indonesian and suffix.english


def test_search_text_follows_quran_template(tmp_path):
    doc = [d for d in _docs(tmp_path) if d.source_id == "quran:2:183"][0]
    lines = doc.search_text.splitlines()
    assert lines[0] == "Al-Quran QS. Al-Baqarah[2]:183"
    assert lines[1] == "Surah: Al-Baqarah"
    assert lines[2] == f"Arabic: {doc.arabic}"
    assert lines[3] == f"Indonesian: {doc.indonesian}"
    assert lines[4] == f"English: {doc.english}"


def test_search_text_follows_bukhari_template_with_clean_reference(tmp_path):
    doc = [d for d in _docs(tmp_path) if d.metadata.get("primary_reference") == "690b"][0]
    lines = doc.search_text.splitlines()
    assert lines[0] == "Sahih al-Bukhari 690b"
    assert lines[1] == f"Arabic: {doc.arabic}"
    assert lines[2] == f"Indonesian: {doc.indonesian}"
    assert lines[3] == f"English: {doc.english}"


def test_per_language_fields_are_raw_text_only(tmp_path):
    for doc in _docs(tmp_path):
        assert doc.search_ar == doc.arabic
        assert doc.search_id == (doc.indonesian or "")
        assert doc.search_en == (doc.english or "")
        assert "Surah:" not in doc.search_id and "Al-Quran" not in doc.search_ar


def test_all_indexed_docs_have_search_text(tmp_path):
    assert all(d.search_text for d in _docs(tmp_path))
```

- [ ] **Step 2:** `uv run pytest tests/test_normalizer.py -v` → FAIL (`ModuleNotFoundError: No module named 'app.indexing.normalizer'`).

- [ ] **Step 3: Minimal impl** — `app/indexing/normalizer.py`

```python
from typing import Iterable, Iterator, Optional

from pydantic import BaseModel

from app.adapters.registry import ResolvedSource
from app.models.document import NormalizedDocument


class IndexedDocument(BaseModel):
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: str
    search_ar: str = ""
    search_id: str = ""
    search_en: str = ""
    sources: list[str]
    raw_locator: object  # dict | list[dict]; validated structurally in tests
    metadata: dict


def compose_search_text(doc: NormalizedDocument) -> str:
    if doc.source_type == "quran":
        head = f"{doc.source_name} {doc.reference}"
        surah = f"Surah: {doc.metadata['surah_name']}"
    else:
        primary = doc.metadata.get("primary_reference")
        head = f"{doc.source_name} {primary}" if primary else f"{doc.source_name} {doc.reference}"
        surah = None
    lines = [head]
    if surah:
        lines.append(surah)
    lines.append(f"Arabic: {doc.arabic}")
    lines.append(f"Indonesian: {doc.indonesian}")
    lines.append(f"English: {doc.english}")
    return "\n".join(lines)


def _indexed(doc: NormalizedDocument, source_key: str) -> IndexedDocument:
    return IndexedDocument(
        source_id=doc.source_id, source_type=doc.source_type, source_name=doc.source_name,
        reference=doc.reference, arabic=doc.arabic, indonesian=doc.indonesian, english=doc.english,
        search_text=compose_search_text(doc),
        search_ar=doc.arabic, search_id=doc.indonesian or "", search_en=doc.english or "",
        sources=[source_key], raw_locator=doc.raw_locator, metadata=dict(doc.metadata),
    )


def _merge_quran(by_id: dict[str, list[tuple[str, NormalizedDocument]]]) -> Iterator[IndexedDocument]:
    for source_id, entries in by_id.items():
        base_key, base = entries[0]
        sources = {base_key}
        raw_locators = [base.raw_locator]
        for other_key, other in entries[1:]:
            sources.add(other_key)
            raw_locators.append(other.raw_locator)
            if base.indonesian is None:
                base = base.model_copy(update={"indonesian": other.indonesian})
            if base.english is None:
                base = base.model_copy(update={"english": other.english})
        languages = sorted({e[1].metadata.get("language", "") for e in entries} - {""})
        metadata = dict(base.metadata)
        metadata.pop("language", None)
        metadata["languages"] = languages
        yield IndexedDocument(
            source_id=base.source_id, source_type=base.source_type, source_name=base.source_name,
            reference=base.reference, arabic=base.arabic,
            indonesian=base.indonesian, english=base.english,
            search_text=compose_search_text(base),
            search_ar=base.arabic, search_id=base.indonesian or "", search_en=base.english or "",
            sources=sorted(sources), raw_locator=raw_locators, metadata=metadata,
        )


def normalize_sources(resolved: Iterable[ResolvedSource]) -> Iterator[IndexedDocument]:
    quran_by_id: dict[str, list[tuple[str, NormalizedDocument]]] = {}
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            if doc.source_type == "quran":
                quran_by_id.setdefault(doc.source_id, []).append((source.source_id, doc))
            else:
                yield _indexed(doc, source.source_id)
    yield from _merge_quran(quran_by_id)
```

Note: `source_type` on `IndexedDocument` may be typed `Literal["quran","hadith","kitab"]` — match the W1 model. Adjust `_merge_quran` so `compose_search_text` sees the merged base (it does: template keys come from the base doc). If the Quran template test fails because `metadata["surah_name"]` was dropped by the language merge, keep all non-`language` base metadata keys (the impl above does).

- [ ] **Step 4:** `uv run pytest tests/test_normalizer.py -v` → 6 passed. Then `uv run pytest -v` → full suite green.

- [ ] **Step 5: Commit**

```bash
git add app/indexing/normalizer.py tests/test_normalizer.py
git commit -m "feat(w2): normalizer with §11 search_text, per-language fields, Quran id/en merge"
```

---

### Task 2.3: Embedding client — protocols + fastembed impls, pin fastembed

**Files:**
- Create: `app/indexing/embedding.py`
- Create: `tests/stubs.py`
- Modify: `pyproject.toml` (pin `fastembed==0.8.0`)
- Test: `tests/test_embedding.py`

**Interfaces:**
- `DenseEncoder` Protocol: `model_name: str`, `dim: int`, `embed(texts: list[str]) -> list[list[float]]`.
- `SparseEncoder` Protocol: `model_name: str`, `encode(texts: list[str]) -> list[SparseVector]` (`qdrant_client.models.SparseVector`).
- `STDense(model_name="intfloat/multilingual-e5-base")` — `dim = 768` as a class constant (no model load needed to know it); wraps `sentence_transformers.SentenceTransformer` lazily on first `embed()`; prepends the E5 `passage: ` prefix to each text explicitly (change record: fastembed 0.8.0 cannot load this model — see spec decision 4).
- `FastembedBM25(model_name="Qdrant/bm25")` — wraps `fastembed.SparseTextEmbedding` lazily; converts `SparseEmbedding` → `SparseVector(indices, values)`.
- `tests/stubs.py` — `StubDense(dim=8)`: deterministic vector per text (hash-seeded, L2-normalized); `StubSparse`: whitespace-token → `SparseVector(indices=sorted stable hashes, values=[1.0,...])`. Both must produce identical output across runs (deterministic).

- [ ] **Step 1: Write the failing test** — `tests/test_embedding.py`

```python
from qdrant_client.models import SparseVector

from app.indexing.embedding import FastembedBM25, STDense
from tests.stubs import StubDense, StubSparse


def test_fastembed_defaults_and_dim_without_loading_models():
    dense = STDense()
    assert dense.model_name == "intfloat/multilingual-e5-base"
    assert dense.dim == 768
    assert FastembedBM25().model_name == "Qdrant/bm25"


def test_stub_dense_is_deterministic_and_normalized():
    a = StubDense().embed(["hello world", "hello world", "other"])
    assert a[0] == a[1] != a[2]
    assert len(a[0]) == StubDense().dim == 8
    assert abs(sum(v * v for v in a[0]) - 1.0) < 1e-6


def test_stub_sparse_is_deterministic():
    s = StubSparse()
    text = "bismillah two words"
    v1 = s.encode([text])
    v2 = s.encode([text])
    assert v1 == v2
    assert isinstance(v1[0], SparseVector)
    assert v1[0].indices and v1[0].values
    assert len(v1[0].indices) == len(v1[0].values)
```

(Keep these tests simple and literal — no clever slicing.)

- [ ] **Step 2:** `uv run pytest tests/test_embedding.py -v` → FAIL.

- [ ] **Step 3: Minimal impl** — `app/indexing/embedding.py` with lazy singleton models:

```python
from typing import Protocol

from qdrant_client.models import SparseVector

DENSE_MODEL = "intfloat/multilingual-e5-base"
SPARSE_MODEL = "Qdrant/bm25"


class DenseEncoder(Protocol):
    model_name: str
    dim: int
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SparseEncoder(Protocol):
    model_name: str
    def encode(self, texts: list[str]) -> list[SparseVector]: ...


class STDense:
    model_name = DENSE_MODEL
    dim = 768
    PASSAGE_PREFIX = "passage: "

    def __init__(self, model_name: str = DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return [list(map(float, vec)) for vec in self._model.encode(
            [self.PASSAGE_PREFIX + t for t in texts], normalize_embeddings=True,
            show_progress_bar=False,
        )]


class FastembedBM25:
    model_name = SPARSE_MODEL

    def __init__(self, model_name: str = SPARSE_MODEL):
        self.model_name = model_name
        self._model = None

    def encode(self, texts: list[str]) -> list[SparseVector]:
        if self._model is None:
            from fastembed import SparseTextEmbedding
            self._model = SparseTextEmbedding(model_name=self.model_name)
        return [
            SparseVector(indices=list(e.indices), values=list(e.values))
            for e in self._model.embed(texts)
        ]
```

`tests/stubs.py`:

```python
import hashlib
import math

from qdrant_client.models import SparseVector


class StubDense:
    model_name = "stub-dense"
    dim = 8

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            seed = hashlib.sha256(text.encode("utf-8")).digest()
            vec = [((seed[i % len(seed)] / 255.0) - 0.5) for i in range(self.dim)]
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class StubSparse:
    model_name = "stub-sparse"

    def encode(self, texts: list[str]) -> list[SparseVector]:
        out = []
        for text in texts:
            tokens = text.lower().split()
            indices = sorted({int.from_bytes(hashlib.sha256(t.encode()).digest()[:4], "big") for t in tokens})
            out.append(SparseVector(indices=indices, values=[1.0] * len(indices)))
        return out
```

- [ ] **Step 4: Pin fastembed** — in `pyproject.toml` change `"fastembed>=0.6"` → `"fastembed==0.8.0"`, run `uv lock`, then `uv run python -c "import fastembed; print(fastembed.__version__ if hasattr(fastembed,'__version__') else 'ok')"` (no big downloads expected — 0.8.0 already installed).

- [ ] **Step 5:** `uv run pytest tests/test_embedding.py -v` → pass; `uv run pytest -v` → full suite green.

- [ ] **Step 6: Commit**

```bash
git add app/indexing/embedding.py tests/stubs.py tests/test_embedding.py pyproject.toml uv.lock
git commit -m "feat(w2): embedding protocols + fastembed dense/BM25 impls, pin fastembed 0.8.0"
```

---

### Task 2.4: Qdrant indexer — schema, UUID5 ids, batched upsert, payload indexes, stats

**Files:**
- Create: `app/indexing/indexer.py`
- Test: `tests/test_indexer.py`

**Interfaces:**
- Consumes: `IndexedDocument`, `DenseEncoder`, `SparseEncoder`, `StubDense`/`StubSparse`.
- Produces:
  - `point_id(source_id: str) -> str` — `str(uuid.uuid5(uuid.NAMESPACE_URL, f"islamic-rag:{source_id}"))`.
  - `ensure_collection(client, name, dense_dim: int, recreate: bool = True) -> None` — named vectors `dense_ar/dense_id/dense_en` (`VectorParams(size=dense_dim, distance=COSINE)`) + sparse `sparse_ar/sparse_id/sparse_en` (`SparseVectorParams(modifier=Modifier.IDF)`); payload indexes `source_type` and `sources` (`PayloadSchemaType.KEYWORD`). `recreate=True` deletes an existing collection first.
  - `index_documents(client, name, docs: Iterable[IndexedDocument], dense: DenseEncoder, sparse: SparseEncoder, batch_size: int = 256, recreate: bool = True) -> IndexStats` — buffers `batch_size` docs; per batch, per language, embeds only non-empty fields; each `PointStruct` carries only the vectors present; `client.upsert(..., wait=True)`; returns `IndexStats(points: int, dense_counts: dict[str, int], sparse_counts: dict[str, int])`.
  - `validate_index(client, name, expected_points: int) -> bool` — `client.count(name, exact=True).count == expected_points`.

- [ ] **Step 1: Write the failing test** — `tests/test_indexer.py`

```python
import json
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance

from app.adapters.registry import load_registry
from app.indexing.indexer import ensure_collection, index_documents, point_id, validate_index
from app.indexing.normalizer import normalize_sources
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _docs(tmp_path):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return list(normalize_sources(load_registry(p, ROOT)))


def test_point_id_is_deterministic_uuid():
    assert point_id("quran:2:183") == point_id("quran:2:183")
    assert point_id("quran:2:183") != point_id("quran:2:184")


def test_index_build_and_idempotent_rebuild(tmp_path):
    client = QdrantClient(":memory:")
    docs = _docs(tmp_path)
    stats = index_documents(client, "test-col", docs, StubDense(), StubSparse(), batch_size=2)
    assert stats.points == 6
    assert all(v == 6 for v in stats.dense_counts.values())
    assert all(v == 6 for v in stats.sparse_counts.values())
    assert validate_index(client, "test-col", expected_points=6)

    stats2 = index_documents(client, "test-col", docs, StubDense(), StubSparse(), batch_size=2)
    assert stats2.points == 6  # recreate → same result, no duplicates
    assert validate_index(client, "test-col", expected_points=6)


def test_schema_has_six_named_vectors_and_payload_indexes(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "test-col", _docs(tmp_path), StubDense(), StubSparse())
    info = client.get_collection("test-col")
    assert set(info.config.params.vectors.keys()) == {"dense_ar", "dense_id", "dense_en"}
    for v in info.config.params.vectors.values():
        assert v.size == StubDense().dim and v.distance == Distance.COSINE
    assert set(info.config.params.sparse_vectors.keys()) == {"sparse_ar", "sparse_id", "sparse_en"}
    assert set(info.payload_schema.keys()) >= {"source_type", "sources"}


def test_point_id_matches_uuid5_and_payload_roundtrip(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "test-col", _docs(tmp_path), StubDense(), StubSparse())
    pid = point_id("quran:2:183")
    point = client.retrieve("test-col", ids=[pid], with_payload=True, with_vectors=True)[0]
    assert point.payload["source_id"] == "quran:2:183"
    assert point.payload["sources"] == ["quran_en", "quran_id"]
    assert isinstance(point.payload["raw_locator"], list)
    assert point.payload["indonesian"] and point.payload["english"]
    assert set(point.vector.keys()) == {"dense_ar", "dense_id", "dense_en",
                                        "sparse_ar", "sparse_id", "sparse_en"}
```

- [ ] **Step 2:** `uv run pytest tests/test_indexer.py -v` → FAIL.

- [ ] **Step 3: Minimal impl** — `app/indexing/indexer.py` (key sketch; complete it):

```python
import uuid
from dataclasses import dataclass, field
from typing import Iterable

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, Modifier, PointStruct, PayloadSchemaType,
    SparseVectorParams, VectorParams,
)

from app.indexing.embedding import DenseEncoder, SparseEncoder
from app.indexing.normalizer import IndexedDocument

LANGS = ("ar", "id", "en")
NAMESPACE = uuid.NAMESPACE_URL


def point_id(source_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"islamic-rag:{source_id}"))


@dataclass
class IndexStats:
    points: int = 0
    dense_counts: dict = field(default_factory=dict)
    sparse_counts: dict = field(default_factory=dict)


def ensure_collection(client, name, dense_dim, recreate=True):
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config={f"dense_{l}": VectorParams(size=dense_dim, distance=Distance.COSINE) for l in LANGS},
            sparse_vectors_config={f"sparse_{l}": SparseVectorParams(modifier=Modifier.IDF) for l in LANGS},
        )
    for field_name in ("source_type", "sources"):
        if field_name not in client.get_collection(name).payload_schema:
            client.create_payload_index(name, field_name=field_name, field_schema=PayloadSchemaType.KEYWORD)


def index_documents(client, name, docs, dense, sparse, batch_size=256, recreate=True):
    ensure_collection(client, name, dense.dim, recreate=recreate)
    stats = IndexStats()
    batch = []
    for doc in docs:
        batch.append(doc)
        if len(batch) >= batch_size:
            _upsert(client, name, batch, dense, sparse, stats)
            batch = []
    if batch:
        _upsert(client, name, batch, dense, sparse, stats)
    return stats


def _upsert(client, name, batch, dense, sparse, stats):
    dense_texts = {l: [d.search_ar if l == "ar" else d.search_id if l == "id" else d.search_en for d in batch if getattr(d, f"search_{l}")] for l in LANGS}
    # embed per language once per batch, keep position maps, build PointStructs with
    # vector dict {"dense_ar": [...], "sparse_ar": SparseVector(...)} for non-empty fields,
    # payload via doc.model_dump(), id via point_id(doc.source_id); upsert(wait=True);
    # update stats counts per language.
    ...
```

Complete `_upsert` carefully: embed each language's non-empty texts **once** (`dense.embed(texts)` / `sparse.encode(texts)`), map results back to the docs that had them, and count per-vector stats. Payload: use `doc.model_dump()` (pydantic v2). `raw_locator` may be dict or list — Qdrant JSON-serializes both.

- [ ] **Step 4:** `uv run pytest tests/test_indexer.py -v` → 4 passed; `uv run pytest -v` → suite green.

- [ ] **Step 5: Commit**

```bash
git add app/indexing/indexer.py tests/test_indexer.py
git commit -m "feat(w2): Qdrant indexer with per-language named vectors and idempotent rebuild"
```

---

### Task 2.5: `build_index.py` CLI

**Files:**
- Create: `scripts/build_index.py` (with `scripts/__init__.py` already present from W1)
- Test: `tests/test_build_cli.py`

**Interfaces:**
- Consumes: `run_audit` from `scripts.validate_sources`, `load_registry`, `normalize_sources`, `index_documents`, `validate_index`, encoders.
- Produces: `build_index(client, collection_name, root, config_path, batch_size=256, recreate=True, dense=None, sparse=None) -> IndexStats` — runs `run_audit(root, config_path)` first (aborts with `BuildError` if False), then normalizes, indexes, and asserts `stats.points == docs_seen` before returning. `main(argv=None) -> int` builds a `QdrantClient(url=...)` (default `--url` `http://localhost:6333`, env `QDRANT_URL` override) + real fastembed encoders; prints ASCII summary lines (`[build] collection=... points=... dense_ar=... ...`), never Arabic; returns 0/1. Arguments: `--url`, `--collection` (default `islamic-sources-v2`), `--source-root` (default `source_truth`), `--config` (default `config/sources.json`), `--batch-size` (default 256), `--no-recreate`.

- [ ] **Step 1: Write the failing test** — `tests/test_build_cli.py`

```python
import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from scripts.build_index import build_index, main
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _config(tmp_path, gates=None):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "quran_en", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-en.json", "language": "en", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    if gates:
        cfg["sources"][0]["expected"] = gates
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return p


def test_build_index_builds_and_validates(tmp_path):
    client = QdrantClient(":memory:")
    stats = build_index(client, "cli-col", ROOT, _config(tmp_path),
                        dense=StubDense(), sparse=StubSparse())
    assert stats.points == 6


def test_build_index_aborts_when_validation_fails(tmp_path):
    client = QdrantClient(":memory:")
    with pytest.raises(Exception):
        build_index(client, "cli-col", ROOT, _config(tmp_path, gates={"surahs": 999}),
                    dense=StubDense(), sparse=StubSparse())
    assert not client.collection_exists("cli-col")  # abort happened before indexing


def test_main_returns_nonzero_without_server(tmp_path, monkeypatch):
    # unreachable URL -> main returns 1 (not an unhandled traceback)
    rc = main(["--url", "http://localhost:59999", "--collection", "nope",
               "--source-root", str(ROOT), "--config", str(_config(tmp_path))])
    assert rc == 1
```

Note: the third test exercises connection-failure handling — `main` must catch connection errors and return 1 with a clear ASCII message (the real encoders may not even load if validation fails first; order the flow so `run_audit` runs before the Qdrant connection is used, and wrap client creation/connectivity in try/except). Keep the real-encoder construction inside `main` lazy or after validation so this test stays fast; a `pytest.raises`-style guard may be needed if fastembed still constructs eagerly — adapt so the test passes without model downloads.

- [ ] **Step 2:** `uv run pytest tests/test_build_cli.py -v` → FAIL.

- [ ] **Step 3: Minimal impl** — `scripts/build_index.py` with `sys.path` bootstrap like `scripts/validate_sources.py` (repo-root insert), `BuildError(Exception)`, the `build_index`/`main` functions, ASCII-only prints.

- [ ] **Step 4:** `uv run pytest tests/test_build_cli.py -v` → 3 passed; `uv run pytest -v` → suite green.

- [ ] **Step 5: Commit**

```bash
git add scripts/build_index.py tests/test_build_cli.py
git commit -m "feat(w2): build_index CLI with validation gate and count verification"
```

---

### Task 2.6: Full verification (fast + slow against the real server)

**Files:**
- Create: `tests/test_build_real.py` (`@pytest.mark.slow`)

- [ ] **Step 1: Write slow tests** — `tests/test_build_real.py`:

```python
import os
from pathlib import Path

import pytest
import requests
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.embedding import FastembedBM25, STDense
from app.indexing.indexer import index_documents, point_id, validate_index
from app.indexing.normalizer import normalize_sources

pytestmark = pytest.mark.slow
ROOT = Path("source_truth")
CONFIG = Path("config/sources.json")
COLLECTION = "islamic-sources-v2"
URL = os.getenv("QDRANT_URL", "http://localhost:6333")


def _server_up() -> bool:
    try:
        requests.get(f"{URL}/collections", timeout=3)
        return True
    except Exception:
        return False


def test_real_normalize_counts_and_unique_ids():
    docs = list(normalize_sources(load_registry(CONFIG, ROOT)))
    assert len(docs) == 13513
    ids = [d.source_id for d in docs]
    assert len(set(ids)) == 13513
    quran = [d for d in docs if d.source_type == "quran"]
    assert len(quran) == 6236
    assert all(d.indonesian and d.english for d in quran)


def test_real_encoders_smoke():
    dense = STDense()
    vecs = dense.embed(["bismillah", "sepuluh"])
    assert len(vecs) == 2 and len(vecs[0]) == dense.dim == 768
    sparse = FastembedBM25().encode(["kitab shalat"])
    assert sparse[0].indices and sparse[0].values


def test_real_build_to_server():
    if not _server_up():
        pytest.skip(f"Qdrant server not reachable at {URL}")
    client = QdrantClient(url=URL)
    stats = index_documents(client, COLLECTION, normalize_sources(load_registry(CONFIG, ROOT)),
                            STDense(), FastembedBM25(), batch_size=256)
    assert stats.points == 13513
    assert all(v == 13513 for v in stats.dense_counts.values())
    assert all(v == 13513 for v in stats.sparse_counts.values())
    assert validate_index(client, COLLECTION, expected_points=13513)
    point = client.retrieve(COLLECTION, ids=[point_id("quran:2:183")],
                            with_payload=True, with_vectors=False)[0]
    assert point.payload["indonesian"] and point.payload["english"]
    assert len(point.payload["raw_locator"]) == 2
```

(The full build takes minutes on CPU — the test is slow-marked and idempotent thanks to `recreate=True`.)

- [ ] **Step 2: Fast suite** — `uv run pytest -v` → all fast tests pass, slow skipped. No downloads, no server needed.

- [ ] **Step 3: Slow suite** — PowerShell: `$env:RUN_SLOW='1'; uv run pytest -m slow -v` → all pass (user's server at `http://localhost:6333` must be up). The build test may take 10–20 min on CPU — acceptable; if the server is unreachable the build test skips with a clear message.

- [ ] **Step 4: CLI end-to-end** — `uv run python scripts/build_index.py` → prints audit lines + `[build] collection=islamic-sources-v2 points=13513 ...`, exit 0. Then run again to confirm idempotency (same counts).

- [ ] **Step 5: Raw integrity** — `git status --short source_truth/` → empty.

---

### Task 2.7: Tick 8-week plan + Week 2 report

**Files:**
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (Week 2 checkboxes)
- Create: `docs/superpowers/reports/2026-08-31-week2-normalization-index.md`

- [ ] **Step 1:** Tick Tasks 2.1–2.5 in the 8-week plan.
- [ ] **Step 2:** Write the report: **What we did** (tasks + commits), **Results** (fast/slow suite totals, build output, counts), **Findings** (e.g. fastembed E5 prefix behavior, BM25 tokenizer notes, idempotency results, anything the review loop caught), **Decisions** (schema A, per-language vectors, UUID5 ids, fastembed pin, payload indexes), **Next** (Week 3 hooks: exact detection, BM25/vector retrieval with per-language routing, source balancing on the payload indexes, eval harness on the graded golden set).
- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md docs/superpowers/reports/2026-08-31-week2-normalization-index.md
git commit -m "docs: week 2 normalization & index report"
```
