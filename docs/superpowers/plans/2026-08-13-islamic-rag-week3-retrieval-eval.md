# Week 3: Retrieval Evaluation & Model Comparison Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a retrieval evaluation harness: 25 annotated questions (ID/EN/AR), 4 embedding models (e5-small/base/large, LaBSE) in per-model Qdrant collections, synonym-based query expansion with A/B comparison, and a CLI that prints per-question top-k results and writes a Markdown report with recall@5/recall@10/MRR@5 per model.

**Architecture:** New `app/retrieval/` package (model catalog, metrics, synonym expansion, Qdrant retriever) on top of the Week 2 `Indexer`/`Embedder`. `scripts/evaluate_retrieval.py` builds any missing per-model collections (reusing `islamic-sources` for the production model), runs base + expanded queries per question, computes metrics, prints a terminal summary, and writes `evaluation/reports/*.md`. Retrieval only — no LLM calls anywhere; all displayed text comes from Qdrant payloads (source truth).

**Tech Stack:** Python 3.13 (uv), Qdrant (Docker), qdrant-client, sentence-transformers, pytest.

## Global Constraints

- Run all commands from repo root `C:\Dev\03_Projects\InternAI`; shell is PowerShell 7 (`pwsh`).
- Use `uv run` for Python; deps already declared in `pyproject.toml`; pytest config `pythonpath = ["."]`.
- `source_truth/` is READ-ONLY — never write, rename, or convert raw files.
- E5 prefixes: passages `"passage: {text}"`, queries `"query: {text}"`; LaBSE uses no prefix.
- Model catalog keys: `e5-small`, `e5-base`, `e5-large`, `labse` (dims 384/768/1024/768).
- Collection naming: reuse `islamic-sources` when the model id == `config/qdrant.json` `embedding_model`; else `islamic-sources-<key>`.
- Expected totals per collection: 19,749 points (quran_id 6,236 + quran_en 6,236 + bukhari 7,277).
- Relevance matching is on payload `source_id` (quran_id/quran_en of the same verse count as one hit).
- Questions file: `evaluation/questions.json` (20–30 entries). Synonyms: `config/synonyms.json`.
- No LLM generation; results come only from Qdrant payloads.
- Tests must not download models: real-model tests gated; unit tests use fakes; Qdrant integration tests skip when daemon down.
- Commits: one per task, message style `feat: ...` / `test: ...` / `docs: ...`.

---

### Task 1: Model catalog (`app/retrieval/models.py`)

**Files:**
- Create: `app/retrieval/__init__.py` (empty), `app/retrieval/models.py`
- Test: `tests/test_model_catalog.py`

**Interfaces:**
- Consumes: nothing.
- Produces (used by Tasks 4, 6):
  - `@dataclass(frozen=True) ModelSpec`: `model_id: str`, `dim: int`, `query_prefix: str | None`
  - `MODEL_CATALOG: dict[str, ModelSpec]` with keys `e5-small`, `e5-base`, `e5-large`, `labse`.

- [ ] **Step 1: Write the failing test** — `tests/test_model_catalog.py`

```python
from app.retrieval.models import MODEL_CATALOG, ModelSpec


def test_catalog_keys_and_specs():
    assert list(MODEL_CATALOG) == ["e5-small", "e5-base", "e5-large", "labse"]
    assert MODEL_CATALOG["e5-small"] == ModelSpec("intfloat/multilingual-e5-small", 384, "query: ")
    assert MODEL_CATALOG["e5-base"] == ModelSpec("intfloat/multilingual-e5-base", 768, "query: ")
    assert MODEL_CATALOG["e5-large"] == ModelSpec("intfloat/multilingual-e5-large", 1024, "query: ")
    assert MODEL_CATALOG["labse"] == ModelSpec("sentence-transformers/LaBSE", 768, None)


def test_spec_is_frozen():
    spec = MODEL_CATALOG["e5-base"]
    try:
        spec.dim = 999
    except Exception:
        pass
    assert spec.dim == 768
```

- [ ] **Step 2: Run to verify failure**

```bash
uv run pytest tests/test_model_catalog.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval'`.

- [ ] **Step 3: Implement** — `app/retrieval/__init__.py` (empty) and `app/retrieval/models.py`

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    dim: int
    query_prefix: str | None


MODEL_CATALOG = {
    "e5-small": ModelSpec("intfloat/multilingual-e5-small", 384, "query: "),
    "e5-base": ModelSpec("intfloat/multilingual-e5-base", 768, "query: "),
    "e5-large": ModelSpec("intfloat/multilingual-e5-large", 1024, "query: "),
    "labse": ModelSpec("sentence-transformers/LaBSE", 768, None),
}
```

- [ ] **Step 4: Run to verify pass**

```bash
uv run pytest tests/test_model_catalog.py -v
```

Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval tests/test_model_catalog.py
git commit -m "feat: retrieval model catalog (e5-small/base/large, labse)"
```

---

### Task 2: Metrics (`app/retrieval/metrics.py`)

**Files:**
- Create: `app/retrieval/metrics.py`
- Test: `tests/test_metrics.py`

**Interfaces:**
- Consumes: nothing.
- Produces (used by Task 6):
  - `recall_at_k(ranked: list[str], expected: set[str], k: int) -> float` — fraction of expected source_ids found among the first k (deduplicated); returns 1.0 if `expected` is empty.
  - `mrr_at_k(ranked: list[str], expected: set[str], k: int) -> float` — reciprocal rank of the first hit among the first k; 0.0 if none.

- [ ] **Step 1: Write the failing test** — `tests/test_metrics.py`

```python
from app.retrieval.metrics import mrr_at_k, recall_at_k


def test_recall_at_k_basic():
    ranked = ["a", "x", "b", "y"]
    assert recall_at_k(ranked, {"a", "b"}, 3) == 1.0
    assert recall_at_k(ranked, {"a", "b"}, 2) == 0.5
    assert recall_at_k(ranked, {"a", "b"}, 1) == 0.5


def test_recall_at_k_dedupes_same_source_id():
    # quran_id and quran_en may both return the same source_id
    ranked = ["quran:2:183", "quran:2:183", "x"]
    assert recall_at_k(ranked, {"quran:2:183"}, 3) == 1.0


def test_recall_at_k_empty_expected():
    assert recall_at_k(["a"], set(), 5) == 1.0


def test_recall_at_k_no_hits():
    assert recall_at_k(["x", "y"], {"a", "b"}, 5) == 0.0


def test_mrr_at_k_hit_at_rank_3():
    assert mrr_at_k(["x", "y", "a"], {"a"}, 5) == 1.0 / 3


def test_mrr_at_k_first_hit_only():
    assert mrr_at_k(["a", "b"], {"a", "b"}, 5) == 1.0


def test_mrr_at_k_no_hit():
    assert mrr_at_k(["x", "y"], {"a"}, 5) == 0.0


def test_mrr_at_k_beyond_k_is_miss():
    assert mrr_at_k(["x", "y", "a"], {"a"}, 2) == 0.0
```

- [ ] **Step 2: Run to verify failure**

```bash
uv run pytest tests/test_metrics.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.metrics'`.

- [ ] **Step 3: Implement** — `app/retrieval/metrics.py`

```python
def recall_at_k(ranked: list[str], expected: set[str], k: int) -> float:
    if not expected:
        return 1.0
    found = {source_id for source_id in ranked[:k] if source_id in expected}
    return len(found) / len(expected)


def mrr_at_k(ranked: list[str], expected: set[str], k: int) -> float:
    for rank, source_id in enumerate(ranked[:k], start=1):
        if source_id in expected:
            return 1.0 / rank
    return 0.0
```

- [ ] **Step 4: Run to verify pass**

```bash
uv run pytest tests/test_metrics.py -v
```

Expected: PASS (8 passed).

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/metrics.py tests/test_metrics.py
git commit -m "feat: retrieval metrics (recall@k, MRR@k)"
```

---

### Task 3: Synonyms + query expansion (`config/synonyms.json`, `app/retrieval/expansion.py`)

**Files:**
- Create: `config/synonyms.json`, `app/retrieval/expansion.py`
- Test: `tests/test_expansion.py`

**Interfaces:**
- Consumes: nothing.
- Produces (used by Task 6):
  - `class SynonymExpander`: `__init__(self, path: Path)`; `expand(self, query: str) -> str`.

**Behavior contract:** `config/synonyms.json` maps canonical term → list of variants. Expansion tokenizes the query on whitespace; for each token matching a canonical or variant (case-insensitive), appends the canonical + all other variants not already present (deduped, original query preserved verbatim at the front). Arabic tokens with the definite-article prefix `ال` (e.g. `الوضوء`) match against the stripped form.

- [ ] **Step 1: Create `config/synonyms.json`**

```json
{
  "wudhu": ["wudu", "wudhlu", "وضوء"],
  "shalat": ["salat", "salah", "solat", "صلاة"],
  "puasa": ["saum", "sawm", "shiyam", "صوم"],
  "zakat": ["zakah", "زكاة"],
  "hajj": ["haji", "حج"],
  "shahada": ["syahadat", "syahadah", "شهادة"],
  "doa": ["dua", "du'a", "دعاء"],
  "nabi": ["prophet", "rasul", "نبي"],
  "malaikat": ["angels", "ملائكة"],
  "surga": ["jannah", "paradise", "جنة"],
  "neraka": ["hell", "jahannam", "جهنم"],
  "kiamat": ["hari akhir", "judgement day", "قيامة"],
  "halal": ["حلال"],
  "haram": ["dilarang", "forbidden", "حرام"]
}
```

- [ ] **Step 2: Write the failing test** — `tests/test_expansion.py`

```python
from pathlib import Path

from app.retrieval.expansion import SynonymExpander

ROOT = Path(__file__).resolve().parents[1]
SYNONYMS = ROOT / "config" / "synonyms.json"


def _expander():
    return SynonymExpander(SYNONYMS)


def test_expands_canonical_term():
    assert _expander().expand("cara wudhu") == "cara wudhu wudu wudhlu وضوء"


def test_expands_variant_to_canonical_and_others():
    assert _expander().expand("cara wudu") == "cara wudu wudhu wudhlu وضوء"


def test_arabic_definite_article_matches():
    out = _expander().expand("كيفية الوضوء")
    assert "وضوء" in out and "wudhu" in out


def test_no_duplicate_terms():
    out = _expander().expand("shalat salat")
    assert out.count("shalat") == 1
    assert out.count("salat") == 1
    assert "صلاة" in out and "salah" in out and "solat" in out


def test_unknown_words_untouched():
    assert _expander().expand("belajar matematika") == "belajar matematika"


def test_empty_query_untouched():
    assert _expander().expand("") == ""


def test_original_query_preserved_at_front():
    out = _expander().expand("Doa dan puasa")
    assert out.startswith("Doa dan puasa ")
```

- [ ] **Step 3: Run to verify failure**

```bash
uv run pytest tests/test_expansion.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.expansion'`.

- [ ] **Step 4: Implement** — `app/retrieval/expansion.py`

```python
import json
from pathlib import Path


class SynonymExpander:
    def __init__(self, path: Path):
        self._index: dict[str, tuple[str, list[str]]] = {}
        data = json.loads(path.read_text(encoding="utf-8"))
        for canonical, variants in data.items():
            for term in (canonical, *variants):
                self._index[term.lower()] = (canonical, variants)

    def expand(self, query: str) -> str:
        tokens = query.split()
        if not tokens:
            return query
        seen = {t.lower() for t in tokens}
        additions: list[str] = []
        for token in tokens:
            entry = self._entry_for(token)
            if entry is None:
                continue
            canonical, variants = entry
            for term in (canonical, *variants):
                if term.lower() not in seen:
                    seen.add(term.lower())
                    additions.append(term)
        return " ".join([*tokens, *additions])

    def _entry_for(self, token: str) -> tuple[str, list[str]] | None:
        key = token.lower()
        entry = self._index.get(key)
        if entry is not None:
            return entry
        if self._is_arabic(token) and key.startswith("ال"):
            return self._index.get(key[2:])
        return None

    @staticmethod
    def _is_arabic(token: str) -> bool:
        return any("\u0600" <= ch <= "\u06FF" for ch in token)
```

- [ ] **Step 5: Run to verify pass**

```bash
uv run pytest tests/test_expansion.py -v
```

Expected: PASS (7 passed).

- [ ] **Step 6: Commit**

```bash
git add config/synonyms.json app/retrieval/expansion.py tests/test_expansion.py
git commit -m "feat: synonym dictionary and query expansion (wudhu/shalat/...)"
```

---

### Task 4: Retriever (`app/retrieval/retriever.py`)

**Files:**
- Create: `app/retrieval/retriever.py`
- Test: `tests/test_retriever.py`

**Interfaces:**
- Consumes: `ModelSpec` (Task 1); `Embedder` protocol from `app.indexing.embedding`; Qdrant client.
- Produces (used by Task 6):
  - `@dataclass RetrievalHit`: `rank: int, score: float, source_key: str, source_id: str, source_type: str, source_name: str, reference: str, arabic: str, indonesian: str | None, english: str | None, metadata: dict, raw_locator: dict`
  - `class Retriever`: `__init__(self, client, *, collection: str, embedder, spec: ModelSpec)`; `search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]` — applies `spec.query_prefix` (if set) to the query, embeds, calls `client.query_points(collection_name=self.collection, query=<vector>, limit=top_k, with_payload=True)`, maps points to hits.

- [ ] **Step 1: Write the failing test** — `tests/test_retriever.py` (unit part)

```python
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import Retriever

BASE_PAYLOAD = {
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


class _RecordingEmbedder:
    def __init__(self):
        self.texts = []

    def encode(self, texts, *, batch_size=32):
        self.texts.extend(texts)
        return [[0.5] * 768 for _ in texts]


class _StubClient:
    def __init__(self, payloads):
        self._payloads = payloads

    def query_points(self, collection_name=None, query=None, limit=None, with_payload=None):
        from qdrant_client.models import ScoredPoint

        points = [
            ScoredPoint(id=i, version=0, score=0.9 - i * 0.1, payload=self._payloads[i])
            for i in range(min(limit, len(self._payloads)))
        ]
        return type("QueryResponse", (), {"points": points})()


def test_e5_query_prefix_applied_and_hits_mapped():
    client = _StubClient([BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["e5-base"])
    hits = retriever.search("cara wudhu", top_k=1)
    assert emb.texts == ["query: cara wudhu"]
    assert len(hits) == 1
    assert hits[0].rank == 1
    assert hits[0].score == 0.9
    assert hits[0].reference == "QS. Al-Ma'idah [5]:6"
    assert hits[0].source_id == "quran:5:6"
    assert hits[0].indonesian == "Wahai orang-orang yang beriman"
    assert hits[0].english is None


def test_labse_no_prefix():
    client = _StubClient([BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["labse"])
    retriever.search("cara wudhu", top_k=1)
    assert emb.texts == ["cara wudhu"]


def test_top_k_limits_results():
    client = _StubClient([BASE_PAYLOAD, BASE_PAYLOAD, BASE_PAYLOAD])
    emb = _RecordingEmbedder()
    retriever = Retriever(client, collection="c", embedder=emb, spec=MODEL_CATALOG["e5-base"])
    hits = retriever.search("q", top_k=2)
    assert [h.rank for h in hits] == [1, 2]
```

- [ ] **Step 2: Run to verify failure**

```bash
uv run pytest tests/test_retriever.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.retriever'`.

- [ ] **Step 3: Implement** — `app/retrieval/retriever.py`

```python
from dataclasses import dataclass

from app.retrieval.models import ModelSpec


@dataclass
class RetrievalHit:
    rank: int
    score: float
    source_key: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None
    english: str | None
    metadata: dict
    raw_locator: dict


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
            limit=top_k,
            with_payload=True,
        )
        hits = []
        for rank, point in enumerate(response.points, start=1):
            payload = point.payload
            hits.append(
                RetrievalHit(
                    rank=rank,
                    score=float(point.score),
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
            )
        return hits
```

- [ ] **Step 4: Run to verify pass**

```bash
uv run pytest tests/test_retriever.py -v
```

Expected: PASS (3 passed).

- [ ] **Step 5: Add the Qdrant integration test** — append to `tests/test_retriever.py`

```python
def _qdrant_or_skip():
    import pytest
    from qdrant_client import QdrantClient

    try:
        client = QdrantClient(url="http://localhost:6333", timeout=2)
        client.get_collections()
        return client
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Qdrant unreachable: {exc}")


def test_retriever_integration_roundtrip():
    import pytest
    from qdrant_client import models

    from app.indexing.embedding import FakeEmbedder

    client = _qdrant_or_skip()
    collection = "test-retriever"
    if client.collection_exists(collection):
        client.delete_collection(collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=models.VectorParams(size=768, distance=models.Distance.COSINE),
    )
    try:
        embedder = FakeEmbedder(dim=768)
        payloads = [BASE_PAYLOAD, {**BASE_PAYLOAD, "source_id": "quran:2:183", "reference": "QS. Al-Baqarah [2]:183"}]
        points = [
            models.PointStruct(id=i, vector=embedder.encode([f"passage {p['reference']}"])[0], payload=p)
            for i, p in enumerate(payloads)
        ]
        client.upsert(collection_name=collection, points=points)
        retriever = Retriever(client, collection=collection, embedder=embedder, spec=MODEL_CATALOG["e5-base"])
        hits = retriever.search("apa saja", top_k=10)
        assert len(hits) == 2
        assert all(isinstance(h.score, float) for h in hits)
        assert [h.rank for h in hits] == [1, 2]
        assert {h.source_id for h in hits} == {"quran:5:6", "quran:2:183"}
        assert all(h.raw_locator["file"] == "quran-uthmani-id.json" for h in hits)
    finally:
        client.delete_collection(collection)
```

- [ ] **Step 6: Run all retriever tests**

```bash
uv run pytest tests/test_retriever.py -v
```

Expected: 3 passed, 1 skipped (or passed) — integration test runs only when Qdrant is up.

- [ ] **Step 7: Commit**

```bash
git add app/retrieval/retriever.py tests/test_retriever.py
git commit -m "feat: Qdrant retriever with model-aware query prefixing"
```

---

### Task 5: Golden question set (`evaluation/questions.json`) + validation test

**Files:**
- Create: `evaluation/questions.json`, `tests/test_questions.py`

**Interfaces:**
- Consumes: `QuranAdapter` (`app.adapters.quran`), `BukhariAdapter` (`app.adapters.bukhari`).
- Produces (used by Task 6): `evaluation/questions.json` — a JSON array of 25 objects `{"id", "language", "question", "expected"}` with `language` ∈ {id, en, ar} and `expected` a non-empty list of source_id strings.

- [ ] **Step 1: Draft the questions** — create `evaluation/questions.json` with these 25 entries (15 id, 6 en, 4 ar). Hadith `expected` rows below are best guesses — verify each with the search snippet in Step 2 and correct the row numbers.

```json
[
  {"id": "Q01", "language": "id", "question": "Bagaimana tata cara berwudhu yang benar?", "expected": ["quran:5:6", "bukhari:book-4:row-1"]},
  {"id": "Q02", "language": "id", "question": "Apa saja yang membatalkan wudhu?", "expected": ["bukhari:book-4:row-5"]},
  {"id": "Q03", "language": "en", "question": "How should one perform wudu (ablution) before prayer?", "expected": ["quran:5:6", "bukhari:book-4:row-1"]},
  {"id": "Q04", "language": "ar", "question": "ما هي فرائض الوضوء؟", "expected": ["quran:5:6"]},
  {"id": "Q05", "language": "id", "question": "Bagaimana tata cara shalat yang benar?", "expected": ["bukhari:book-8:row-1"]},
  {"id": "Q06", "language": "id", "question": "Apa hukum orang yang meninggalkan shalat?", "expected": ["quran:74:43", "bukhari:book-8:row-5"]},
  {"id": "Q07", "language": "en", "question": "What is the importance of prayer (salat) in Islam?", "expected": ["quran:29:45", "quran:2:43"]},
  {"id": "Q08", "language": "ar", "question": "ما حكم ترك الصلاة؟", "expected": ["quran:74:43"]},
  {"id": "Q09", "language": "id", "question": "Bagaimana tata cara puasa di bulan Ramadhan?", "expected": ["quran:2:183", "quran:2:184", "quran:2:185"]},
  {"id": "Q10", "language": "id", "question": "Apa saja yang membatalkan puasa?", "expected": ["bukhari:book-31:row-1"]},
  {"id": "Q11", "language": "en", "question": "Why do Muslims fast during the month of Ramadan?", "expected": ["quran:2:183"]},
  {"id": "Q12", "language": "id", "question": "Berapa ukuran zakat fitrah yang harus dikeluarkan?", "expected": ["bukhari:book-25:row-1"]},
  {"id": "Q13", "language": "id", "question": "Siapa saja golongan yang berhak menerima zakat?", "expected": ["quran:9:60"]},
  {"id": "Q14", "language": "en", "question": "What are the five pillars of Islam?", "expected": ["bukhari:book-2:row-1"]},
  {"id": "Q15", "language": "id", "question": "Kapan ibadah haji menjadi wajib bagi seorang muslim?", "expected": ["quran:3:97"]},
  {"id": "Q16", "language": "id", "question": "Apa saja rukun-rukun haji?", "expected": ["bukhari:book-26:row-1"]},
  {"id": "Q17", "language": "ar", "question": "ما هي أركان الإسلام؟", "expected": ["bukhari:book-2:row-1"]},
  {"id": "Q18", "language": "id", "question": "Bagaimana peran niat dalam sebuah amal ibadah?", "expected": ["bukhari:book-1:row-1"]},
  {"id": "Q19", "language": "id", "question": "Apa itu tauhid dan apa dalilnya?", "expected": ["quran:112:1", "quran:112:2", "quran:112:3", "quran:112:4", "quran:47:19"]},
  {"id": "Q20", "language": "en", "question": "How should a Muslim make dua (supplication) to Allah?", "expected": ["bukhari:book-75:row-1"]},
  {"id": "Q21", "language": "id", "question": "Bagaimana adab berbakti kepada kedua orang tua?", "expected": ["quran:17:23", "bukhari:book-73:row-1"]},
  {"id": "Q22", "language": "id", "question": "Apa hukum riba dalam Islam?", "expected": ["quran:2:275"]},
  {"id": "Q23", "language": "en", "question": "What does Islam teach about honesty and truthfulness?", "expected": ["quran:9:119", "quran:33:70"]},
  {"id": "Q24", "language": "id", "question": "Bagaimana cara bertaubat dari dosa?", "expected": ["quran:66:8", "quran:39:53"]},
  {"id": "Q25", "language": "ar", "question": "ما هي شروط التوبة المقبولة؟", "expected": ["bukhari:book-76:row-1"]}
]
```

- [ ] **Step 2: Verify every hadith `expected` row by searching the corpus** — for each guessed `bukhari:book-N:row-M`, find the right row with a keyword search and fix the JSON. Example for wudhu (book 4):

```bash
uv run python -c "
import json, pathlib
p = pathlib.Path('source_truth/hadist/bukhari/bukhari_4.json')
rows = json.loads(p.read_text(encoding='utf-8'))
for i, r in enumerate(rows, 1):
    text = (r.get('indonesian','') + ' ' + r.get('english','')).lower()
    if any(k in text for k in ('wudhu','wudu','ablution')):
        print(i, '|', r['reference'][:90])
"
```

Run the same snippet per book with suitable keywords:
- book 1 (`bukhari_1.json`): `niat`, `intention` (Q18)
- book 2 (`bukhari_2.json`): `islam dibangun`, `five` (Q14, Q17)
- book 4 (`bukhari_4.json`): `wudhu`, `ablution`, `batal` (Q01–Q04)
- book 8 (`bukhari_8.json`): `shalat`, `prayer`, `meninggalkan` (Q05, Q06)
- book 25 (`bukhari_25.json`): `fitrah`, `sha'` (Q12)
- book 26 (`bukhari_26.json`): `rukun haji`, `ihram` (Q16)
- book 31 (`bukhari_31.json`): `membatalkan puasa`, `makan`, `drink` (Q10)
- book 73 (`bukhari_73.json`): `orang tua`, `parents` (Q21)
- book 75 (`bukhari_75.json`): `doa`, `invocation`, `supplication` (Q20)
- book 76 (`bukhari_76.json`): `taubat`, `repent` (Q25)

For each `expected` id, note the chosen row and its reference; update the JSON. Pick rows whose Indonesian text clearly answers the question (aim for the most direct, well-known hadith per question).

- [ ] **Step 3: Write the validation test** — `tests/test_questions.py`

```python
import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

ROOT = Path(__file__).resolve().parents[1]


def _load_questions() -> list[dict]:
    path = ROOT / "evaluation" / "questions.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list) and 20 <= len(data) <= 30, "expected 20-30 questions"
    return data


def test_question_structure():
    for q in _load_questions():
        assert set(q) == {"id", "language", "question", "expected"}, q.get("id")
        assert q["language"] in ("id", "en", "ar"), q["id"]
        assert isinstance(q["question"], str) and q["question"].strip(), q["id"]
        assert isinstance(q["expected"], list) and q["expected"], q["id"]
        assert all(isinstance(e, str) for e in q["expected"]), q["id"]


def test_question_language_mix():
    langs = [q["language"] for q in _load_questions()]
    assert all(lang in langs for lang in ("id", "en", "ar"))


def test_expected_ids_exist_in_source_truth():
    ids = set()
    for fname, language in (("quran-uthmani-id.json", "id"), ("quran-uthmani-en.json", "en")):
        for doc in QuranAdapter(language=language).iter_documents(ROOT / "source_truth" / fname):
            ids.add(doc.source_id)
    for path in sorted((ROOT / "source_truth" / "hadist" / "bukhari").glob("bukhari_*.json")):
        book_file_no = int(path.stem.split("_")[1])
        for doc in BukhariAdapter(book_file_no=book_file_no).iter_documents(path):
            ids.add(doc.source_id)
    for q in _load_questions():
        for expected in q["expected"]:
            assert expected in ids, f"{q['id']}: expected id {expected!r} not in source_truth"
```

- [ ] **Step 4: Run the validation test**

```bash
uv run pytest tests/test_questions.py -v
```

Expected: PASS (3 passed) — fixes any malformed entries or wrong ids (also the guard that catches wrong guessed rows).

- [ ] **Step 5: Full fast suite**

```bash
uv run pytest -q -m "not slow"
```

Expected: all green (prior tests + new model catalog/metrics/expansion/retriever/questions tests).

- [ ] **Step 6: Commit**

```bash
git add evaluation/questions.json tests/test_questions.py
git commit -m "feat: golden question set (25 ID/EN/AR) with validation test"
```

- [ ] **Step 7: REVIEW GATE — user checks the golden answers.** Show the user the final `questions.json` (with verified rows) and wait for their confirmation before the first full eval run. This is the ground truth for mentor tasks 3–4.

---

### Task 6: Evaluation CLI (`scripts/evaluate_retrieval.py`)

**Files:**
- Create: `scripts/evaluate_retrieval.py`

**Interfaces:**
- Consumes: `MODEL_CATALOG` (Task 1), `recall_at_k`/`mrr_at_k` (Task 2), `SynonymExpander` (Task 3), `Retriever` (Task 4), `evaluation/questions.json` (Task 5), `MultilingualE5Embedder`/`Indexer`/`enabled_sources` (Week 2), `config/qdrant.json`, `config/sources.json`.
- Produces: terminal summary + `evaluation/reports/YYYY-MM-DD-<models>-<expansion>.md`.

- [ ] **Step 1: Write the failing test** (CLI smoke)

```bash
uv run python scripts/evaluate_retrieval.py --help
```

Expected: FAIL — file not found.

- [ ] **Step 2: Implement** — `scripts/evaluate_retrieval.py`

```python
import argparse
import json
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.indexing.embedding import MultilingualE5Embedder
from app.indexing.indexer import Indexer
from app.registry import enabled_sources
from app.retrieval.expansion import SynonymExpander
from app.retrieval.metrics import mrr_at_k, recall_at_k
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import Retriever

EXPECTED_TOTAL = 19_749


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _snip(text: str | None, limit: int = 60) -> str:
    if not text:
        return ""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _esc(text: str) -> str:
    return text.replace("|", "\\|")


def _collect_source_ids(client, collection: str) -> set[str]:
    ids: set[str] = set()
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=collection,
            limit=1000,
            offset=offset,
            with_payload=["source_id"],
        )
        for point in page:
            ids.add(point.payload["source_id"])
        if offset is None:
            return ids


def _metrics_for(hits, expected: set[str], top_k: int) -> tuple[float, float, float]:
    ranked = [h.source_id for h in hits]
    return (
        recall_at_k(ranked, expected, 5),
        recall_at_k(ranked, expected, top_k),
        mrr_at_k(ranked, expected, 5),
    )


def _build_collection(client, key, spec, base_collection, production_model_id, sources, rebuild, batch_size):
    collection = base_collection if spec.model_id == production_model_id else f"{base_collection}-{key}"
    exists = client.collection_exists(collection)
    if exists and not rebuild:
        return collection, False
    print(f"building collection {collection} with {spec.model_id} ...", flush=True)
    embedder = MultilingualE5Embedder(model_name=spec.model_id)
    indexer = Indexer(client, collection=collection, vector_size=spec.dim)
    indexer.build(
        sources, embedder, rebuild=rebuild, batch_size=batch_size,
        progress=lambda source_key, done, total: (
            print(f"  {source_key}: {done}", flush=True)
            if done % (batch_size * 20) < batch_size else None
        ),
    )
    return collection, True


def _first_hit_rank(hits, expected: set[str]):
    for h in hits:
        if h.source_id in expected:
            return h.rank
    return None


def _print_terminal(models, variants, summaries, questions, results):
    for variant in variants:
        print(f"\nSummary ({variant} queries):")
        print(f"  {'model':<10} {'recall@5':>9} {'recall@10':>10} {'MRR@5':>8}")
        for key in models:
            r5, r10, mrr = summaries[(key, variant)]
            print(f"  {key:<10} {r5:>9.3f} {r10:>10.3f} {mrr:>8.3f}")
    print("\nPer-question first-hit rank (base/expanded; '-' = miss):")
    for q in questions:
        expected = set(q["expected"])
        parts = [f"{q['id']} [{q['language']}] {q['question'][:44]}"]
        for key in models:
            if len(variants) == 2:
                rb = _first_hit_rank(results[(key, "base")][q["id"]], expected)
                re_ = _first_hit_rank(results[(key, "expanded")][q["id"]], expected)
                parts.append(f"{key}={rb}/{re_}")
            else:
                r = _first_hit_rank(results[(key, variants[0])][q["id"]], expected)
                parts.append(f"{key}={r}")
        print("  " + " | ".join(parts))


def _write_report(path, models, variants, summaries, questions, results, top_k, expansion_mode):
    lines = [
        f"# Retrieval Evaluation — {date.today().isoformat()}",
        "",
        f"- Models: {', '.join(models)} (top-k: {top_k})",
        f"- Questions: {len(questions)}",
        f"- Expansion: {expansion_mode}",
        "",
    ]
    for variant in variants:
        lines += [f"## Summary ({variant} queries)", "", "| model | recall@5 | recall@10 | MRR@5 |", "|---|---|---|---|"]
        for key in models:
            r5, r10, mrr = summaries[(key, variant)]
            lines.append(f"| {key} | {r5:.3f} | {r10:.3f} | {mrr:.3f} |")
        lines.append("")
    for q in questions:
        lines += [f"## {q['id']} [{q['language']}] {q['question']}", "", f"Expected: {', '.join(q['expected'])}"]
        for key in models:
            for variant in variants:
                lines += ["", f"### {key} ({variant})", "", "| rank | score | source | reference | text | translation |", "|---|---|---|---|---|---|"]
                for h in results[(key, variant)][q["id"]]:
                    translation = h.indonesian or h.english or ""
                    lines.append(
                        f"| {h.rank} | {h.score:.4f} | {_esc(h.source_name)} | {_esc(h.reference)} | {_esc(_snip(h.arabic))} | {_esc(_snip(translation))} |"
                    )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate retrieval across embedding models.")
    parser.add_argument("--questions", type=Path, default=PROJECT_ROOT / "evaluation" / "questions.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config" / "sources.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--models", default=",".join(MODEL_CATALOG))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--expansion", choices=("compare", "none", "expanded"), default="compare",
                        help="compare: base + expanded queries; none: base only; expanded: expanded only")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--rebuild", action="store_true", help="rebuild every requested model collection")
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    model_keys = [k.strip() for k in args.models.split(",") if k.strip()]
    for key in model_keys:
        if key not in MODEL_CATALOG:
            print(f"error: unknown model key {key!r}; known: {', '.join(MODEL_CATALOG)}", file=sys.stderr)
            return 1

    questions = _read_json(args.questions)
    if not (20 <= len(questions) <= 30):
        print(f"warning: expected 20-30 questions, found {len(questions)}")
    for q in questions:
        for field in ("id", "language", "question", "expected"):
            if field not in q:
                print(f"error: question missing field {field!r}: {q}", file=sys.stderr)
                return 1

    sources = enabled_sources(args.config)
    base_collection = qdrant_cfg["collection"]
    production_model_id = qdrant_cfg["embedding_model"]

    collections: dict[str, str] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        collection, _ = _build_collection(
            client, key, spec, base_collection, production_model_id, sources, args.rebuild, args.batch_size
        )
        count = client.count(collection, exact=True).count
        if count != EXPECTED_TOTAL:
            print(f"warning: collection {collection} has {count} points, expected {EXPECTED_TOTAL}")
        collections[key] = collection

    known_ids = _collect_source_ids(client, collections[model_keys[0]])
    for q in questions:
        for expected_id in q["expected"]:
            if expected_id not in known_ids:
                print(f"warning: {q['id']}: expected id {expected_id} not found in index")

    expander = SynonymExpander(args.synonyms) if args.expansion != "none" else None
    variants = {"none": ["base"], "expanded": ["expanded"], "compare": ["base", "expanded"]}[args.expansion]

    results: dict[tuple[str, str], dict[str, list]] = {}
    summaries: dict[tuple[str, str], tuple[float, float, float]] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        embedder = MultilingualE5Embedder(model_name=spec.model_id)
        retriever = Retriever(client, collection=collections[key], embedder=embedder, spec=spec)
        for variant in variants:
            hits_by_q = {}
            for q in questions:
                query = expander.expand(q["question"]) if variant == "expanded" else q["question"]
                hits_by_q[q["id"]] = retriever.search(query, top_k=args.top_k)
            results[(key, variant)] = hits_by_q
            rows = [_metrics_for(hits_by_q[q["id"]], set(q["expected"]), args.top_k) for q in questions]
            summaries[(key, variant)] = (
                sum(r[0] for r in rows) / len(rows),
                sum(r[1] for r in rows) / len(rows),
                sum(r[2] for r in rows) / len(rows),
            )

    _print_terminal(model_keys, variants, summaries, questions, results)
    report = args.report or (
        PROJECT_ROOT / "evaluation" / "reports" / f"{date.today().isoformat()}-{'-'.join(model_keys)}-{args.expansion}.md"
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    _write_report(report, model_keys, variants, summaries, questions, results, args.top_k, args.expansion)
    print(f"\nreport written: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: Verify CLI smoke**

```bash
uv run python scripts/evaluate_retrieval.py --help
```

Expected: usage text; exit 0.

- [ ] **Step 4: Fail-fast check (Qdrant down path)** — if Qdrant is not running:

```bash
uv run python scripts/evaluate_retrieval.py --models e5-base
```

Expected: `error: cannot reach Qdrant at http://localhost:6333: ...` on stderr; exit 1 (not a traceback).

- [ ] **Step 5: Run the full fast suite**

```bash
uv run pytest -q -m "not slow"
```

Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add scripts/evaluate_retrieval.py
git commit -m "feat: evaluate_retrieval CLI (per-question top-k, metrics, markdown report)"
```

---

### Task 7: First full eval run (manual, gated)

- [ ] **Step 1: Start Docker Desktop + Qdrant**

```powershell
Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
$deadline = (Get-Date).AddSeconds(180)
while ((Get-Date) -lt $deadline) {
  docker info --format '{{.ServerVersion}}' 2>$null && break
  Start-Sleep -Seconds 5
}
docker compose up -d qdrant
Invoke-RestMethod http://localhost:6333/healthz
```

Expected: `status` `ok`.

- [ ] **Step 2: Full run with all 4 models + expansion A/B**

```bash
uv run python scripts/evaluate_retrieval.py --models e5-base,e5-small,e5-large,labse --compare-expansion
```

Expected: first run downloads 3 new models (e5-small ~470 MB, e5-large ~2.2 GB, LaBSE ~1.8 GB) and builds 4 collections (19,749 points each; e5-base builds into `islamic-sources`). Embedding all 4 models on the RTX 4050 takes roughly 10–20 min total. Then terminal summary + per-question hit ranks + report at `evaluation/reports/2026-08-13-e5-base-e5-small-e5-large-labse-compare.md`.

- [ ] **Step 3: Review the report** (user + mentor): per-question top-k listings with score/source/reference/text/translation; summary tables per model; base vs expanded comparison.

- [ ] **Step 4: Iterate** — tune `config/synonyms.json` (add terms that clearly failed), fix any `expected` golden ids that were wrong, rerun (rebuild only if embedding changed — query-side changes need no rebuild).

- [ ] **Step 5: Sanity check run with one model** (fast path to confirm no rebuild happens when collections exist):

```bash
uv run python scripts/evaluate_retrieval.py --models e5-base --expansion compare
```

Expected: no "building collection" line; eval completes in ~1–2 min.

---

## Self-Review Notes

- **Spec coverage:** sample questions (Task 5), top-k display with source/reference/text/score (Tasks 4+6 report format), relevance checking (metrics + per-question listings, Tasks 2+6), model comparison (Tasks 1+6 summary tables), synonyms/expansion (Task 3) with A/B (Task 6), no LLM (retrieval only, everything from payloads). DoD counts (19,749 per collection) enforced in Task 6 warnings.
- **Type consistency:** `RetrievalHit` field names used identically in Task 6 (`h.source_id`, `h.rank`, `h.score`, `h.reference`, `h.arabic`, `h.indonesian`, `h.english`, `h.source_name`); `ModelSpec` fields (`model_id`, `dim`, `query_prefix`) consistent Tasks 1/4/6; `SynonymExpander(path)`/`expand(query)` consistent Tasks 3/6; metrics signatures consistent Tasks 2/6.
- **Known limitations (documented for later):** expansion is token-level only (Indonesian prefixed forms like "berwudhu" not handled); Arabic diacritized tokens beyond simple `ال` stripping not handled; hadith golden rows must be verified in Task 5 Step 2 (guesses in the JSON draft are deliberate — the validation test in Step 3/4 catches wrong ones).
