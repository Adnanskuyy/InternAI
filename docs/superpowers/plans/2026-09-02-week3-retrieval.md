# Week 3 — Retrieval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Week 3 retrieval per the approved spec `docs/superpowers/specs/2026-09-02-week3-retrieval-design.md`: exact reference detection (§18), BM25 sparse + routed dense retrieval, source-balanced pools (§20), completed §27 metrics, reference probe set, and the eval CLI with the first baseline run.

**Architecture:** Four single-concern modules under `app/retrieval/` (`exact`, `dense`, `sparse`, `balanced`) composed by a `BalancedRetriever` facade; per-language routing selects the `dense_{lang}`/`sparse_{lang}` named vectors built in Week 2; eval harness in `scripts/evaluate_retrieval.py` reports per-language metrics incl. direct-Arabic baseline.

**Tech Stack:** Python 3.13 + uv, pytest, pydantic v2, qdrant-client (Query API + local mode for fast tests), sentence-transformers (E5 query prefix), fastembed 0.8.0 (BM25 sparse).

## Global Constraints

- Branch: `v2-rebuild`. One commit per task, TDD (failing test → minimal impl → pass → commit).
- Raw `source_truth/` is read-only — never modified (Pedoman §3).
- No LLM-generated religious text anywhere; retrieval is deterministic.
- Fast suite must never download models or need a server: use `tests/stubs.py` + `QdrantClient(":memory:")` (conftest shim handles payload indexes).
- Default retriever stays dense (`paths=("dense",)`) until a fusion/rerank config beats it on graded nDCG@10 (v1 guardrail).
- Query-side E5 prefix is `query: `; document-side `passage: ` stays untouched.
- CSV/report files written UTF-8; console output ASCII-only.
- Run tests with `uv run pytest`; slow tests gated by `RUN_SLOW=1` (PowerShell: `$env:RUN_SLOW='1'; uv run pytest`).
- Windows/PowerShell: quote paths with spaces; use `;` not `&&` when a failure is non-fatal.

---

### Task 1: Metrics completion (§27) + `recall_at_k` k≤0 guard

**Files:**
- Modify: `evaluation/metrics.py`
- Modify: `tests/test_metrics.py`

**Interfaces:**
- Consumes: existing `ndcg_at_k(retrieved, grades, k)`, `recall_at_k(retrieved, expected, k)`.
- Produces: `mrr(retrieved: list[str], expected: list[str], k: int) -> float`; `hit_rate(retrieved: list[str], expected: list[str], k: int) -> float`; `precision_at_k(retrieved: list[str], expected: list[str], k: int) -> float`; `exact_reference_accuracy(matches: list[bool]) -> float`. All used later by `scripts/evaluate_retrieval.py` (Task 9).

- [ ] **Step 1: Write the failing tests**

The file already imports `ndcg_at_k, recall_at_k` from `evaluation.metrics` (line 5). Replace that import line with:

```python
from evaluation.metrics import (
    exact_reference_accuracy,
    hit_rate,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
```

Then append to `tests/test_metrics.py`:

```python
def test_recall_at_k_guards_non_positive_k():
    assert recall_at_k(["a"], ["a"], 0) == 0.0
    assert recall_at_k(["a"], ["a"], -1) == 0.0


def test_mrr_first_and_second_hit():
    assert mrr(["bukhari:book-2:row-1", "quran:2:183"], ["quran:2:183"], 10) == 0.5
    assert mrr(["quran:2:183"], ["quran:2:183"], 10) == 1.0


def test_mrr_miss_or_empty():
    assert mrr(["a", "b"], ["c"], 10) == 0.0
    assert mrr([], ["c"], 10) == 0.0
    assert mrr(["a"], ["c"], 0) == 0.0


def test_hit_rate_binary_per_question():
    assert hit_rate(["a", "b"], ["b"], 10) == 1.0
    assert hit_rate(["a", "b"], ["c"], 10) == 0.0
    assert hit_rate(["a"], ["a"], 0) == 0.0


def test_precision_at_k_counts_expected_over_k():
    assert precision_at_k(["a", "x", "b"], ["a", "b"], 4) == 0.5
    assert precision_at_k(["a"], ["a"], 0) == 0.0


def test_exact_reference_accuracy():
    assert exact_reference_accuracy([True, True, False, True]) == 0.75
    assert exact_reference_accuracy([]) == 0.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_metrics.py -v`
Expected: FAIL — `ImportError: cannot import name 'hit_rate'`

- [ ] **Step 3: Implement**

In `evaluation/metrics.py` add after `recall_at_k`, and change `recall_at_k`'s guard line to include `k <= 0`:

```python
def recall_at_k(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    top = set(retrieved[:k])
    return sum(1 for doc_id in expected if doc_id in top) / len(expected)


def mrr(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    for rank, doc_id in enumerate(retrieved[:k], start=1):
        if doc_id in expected:
            return 1.0 / rank
    return 0.0


def hit_rate(retrieved: list[str], expected: list[str], k: int) -> float:
    if not expected or k <= 0:
        return 0.0
    return 1.0 if set(retrieved[:k]) & set(expected) else 0.0


def precision_at_k(retrieved: list[str], expected: list[str], k: int) -> float:
    if k <= 0:
        return 0.0
    return len(set(retrieved[:k]) & set(expected)) / k


def exact_reference_accuracy(matches: list[bool]) -> float:
    if not matches:
        return 0.0
    return sum(1 for m in matches if m) / len(matches)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_metrics.py -v`
Expected: PASS (all)

- [ ] **Step 5: Commit**

```bash
git add evaluation/metrics.py tests/test_metrics.py
git commit -m "feat(w3): §27 metrics (mrr, hit_rate, precision@k, exact-ref accuracy) + recall k<=0 guard"
```

---

### Task 2: Query-side E5 prefix (`STDense.embed_queries`)

**Files:**
- Modify: `app/indexing/embedding.py`
- Modify: `tests/stubs.py`
- Modify: `tests/test_embedding.py`

**Interfaces:**
- Consumes: existing `DenseEncoder`/`SparseEncoder` protocols, `STDense`, `StubDense`.
- Produces: `DenseEncoder` protocol gains `embed_queries(self, texts: list[str]) -> list[list[float]]`; `STDense.QUERY_PREFIX = "query: "` and `STDense.embed_queries` (lazy-load, same normalize settings). `StubDense.embed_queries` mirrors the real code path (prefix applied before hashing). Used by `DenseRetriever` (Task 5).

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_embedding.py`:

```python
def test_embed_queries_exists_on_protocol_implementations():
    # DenseEncoder is a non-runtime_checkable Protocol; assert structurally.
    assert hasattr(STDense, "embed_queries")
    assert hasattr(StubDense, "embed_queries")


def test_stdense_query_prefix_constant():
    assert STDense.QUERY_PREFIX == "query: "
    assert STDense.PASSAGE_PREFIX == "passage: "


def test_stub_dense_embed_queries_applies_prefix():
    stub = StubDense()
    plain = stub.embed(["hello"])
    queried = stub.embed_queries(["hello"])
    assert queried != plain  # "query: hello" hashes differently from "hello"
    assert queried == stub.embed(["query: hello"])
    assert stub.embed_queries(["a", "a"])[0] == stub.embed_queries(["a", "a"])[1]
```

Also extend the import lines at the top of the file:

```python
from app.indexing.embedding import FastembedBM25, STDense
from tests.stubs import StubDense
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_embedding.py -v`
Expected: FAIL — `AssertionError: assert hasattr(STDense, 'embed_queries')`

- [ ] **Step 3: Implement**

In `app/indexing/embedding.py` update the protocol and `STDense`:

```python
class DenseEncoder(Protocol):
    model_name: str
    dim: int
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def embed_queries(self, texts: list[str]) -> list[list[float]]: ...
```

```python
class STDense:
    model_name = DENSE_MODEL
    dim = 768
    PASSAGE_PREFIX = "passage: "
    QUERY_PREFIX = "query: "

    def __init__(self, model_name: str = DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def _encode(self, prefixed: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        encoded = self._model.encode(
            prefixed, normalize_embeddings=True, show_progress_bar=False,
        )
        return [list(map(float, vec)) for vec in encoded]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.PASSAGE_PREFIX + t for t in texts])

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.QUERY_PREFIX + t for t in texts])
```

In `tests/stubs.py` add to `StubDense`:

```python
    QUERY_PREFIX = "query: "

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self.embed([self.QUERY_PREFIX + t for t in texts])
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_embedding.py tests/test_indexer.py -v`
Expected: PASS (StubDense now satisfies the protocol everywhere; indexer tests unaffected)

- [ ] **Step 5: Commit**

```bash
git add app/indexing/embedding.py tests/stubs.py tests/test_embedding.py
git commit -m "feat(w3): query-side 'query: ' E5 prefix via STDense.embed_queries + protocol"
```

---

### Task 3: `base.py` (RetrievalHit, pools) + `language.py` (routing helper)

**Files:**
- Create: `app/retrieval/base.py`
- Create: `app/retrieval/language.py`
- Create: `tests/test_language.py`

**Interfaces:**
- Produces: `RetrievalHit(source_id: str, score: float, rank: int, origin: str, payload: dict)` dataclass (`origin ∈ {"exact","dense","sparse"}`); constants `QURAN_POOL = 15`, `HADITH_POOL = 20`, `ROUTABLE_LANGS = ("ar", "id", "en")`; `detect_language(text: str) -> str` (Arabic script → `"ar"`, else ID/EN stopword overlap, tie/no-signal → `"id"`, non-string input → `ValueError`). Used by Tasks 4–7 and 9.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_language.py`:

```python
import pytest

from app.retrieval.language import detect_language


def test_arabic_script_detected():
    assert detect_language("ما هي فرائض الوضوء؟") == "ar"


def test_indonesian_stopwords_win():
    assert detect_language("Bagaimana tata cara berwudhu yang benar?") == "id"


def test_english_stopwords_win():
    assert detect_language("What are the five pillars of Islam?") == "en"


def test_tie_defaults_to_indonesian():
    assert detect_language("wudhu requirements list") == "id"


def test_empty_defaults_to_indonesian():
    assert detect_language("") == "id"


def test_non_string_raises():
    with pytest.raises(ValueError):
        detect_language(None)  # type: ignore[arg-type]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_language.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.language'`

- [ ] **Step 3: Implement**

Create `app/retrieval/base.py`:

```python
from dataclasses import dataclass, field

QURAN_POOL = 15
HADITH_POOL = 20
ROUTABLE_LANGS = ("ar", "id", "en")


@dataclass
class RetrievalHit:
    source_id: str
    score: float
    rank: int
    origin: str  # "exact" | "dense" | "sparse"
    payload: dict = field(default_factory=dict)
```

Create `app/retrieval/language.py`:

```python
import re

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")

ID_STOPWORDS = {
    "yang", "apa", "apakah", "bagaimana", "siapa", "berapa", "adalah", "itu",
    "dan", "dengan", "dalam", "untuk", "tidak", "saja", "cara", "hukum",
}
EN_STOPWORDS = {
    "what", "how", "who", "when", "why", "which", "is", "are", "the", "of",
    "to", "in", "on", "for", "and", "does", "do", "a", "an", "should",
}

DEFAULT_LANG = "id"


def detect_language(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError(f"query must be a string, got {type(text).__name__}")
    if ARABIC_RE.search(text):
        return "ar"
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    id_score = sum(1 for t in tokens if t in ID_STOPWORDS)
    en_score = sum(1 for t in tokens if t in EN_STOPWORDS)
    if id_score > en_score:
        return "id"
    if en_score > id_score:
        return "en"
    return DEFAULT_LANG
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_language.py -v`
Expected: PASS. Sanity-check the classifier cases: "Bagaimana tata cara berwudhu yang benar?" tokens include bagaimana/yang/cara (id=3) vs none (en=0) → `id`. "What are the five pillars of Islam?" → what/are/the/of (en=4) → `en`. "wudhu requirements list" → no hits either side → tie → `id`.

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/base.py app/retrieval/language.py tests/test_language.py
git commit -m "feat(w3): RetrievalHit + §20 pool constants + minimal language router"
```

---

### Task 4: Exact reference detection (`exact.py`, §18)

**Files:**
- Create: `app/retrieval/exact.py`
- Create: `tests/test_exact.py`

**Interfaces:**
- Consumes: `ResolvedSource` iterable from `app.adapters.registry.load_registry` (adapters yield `NormalizedDocument` with `metadata["surah_id"]`, `metadata["surah_name"]`, `metadata["surah_translation"]`, `metadata["surah_name_ar"]` for quran; `metadata["primary_reference"]` for bukhari).
- Produces: `ExactMatch(source_id: str, matched_text: str, kind: str)` (`kind ∈ {"quran_numeric","quran_surah_name","bukhari_primary"}`); `ExactDetector(surah_aliases: dict[str, int], bukhari_primary: dict[str, list[str]]).detect(query: str) -> list[ExactMatch]`; `build_surah_aliases(resolved) -> dict[str, int]`; `build_bukhari_primary(resolved) -> dict[str, list[str]]` (a name mapping to several surah ids is ambiguous and is **excluded** from the alias map — deviation 2026-09-02: the real corpus shares Indonesian translation names across surahs, e.g. "Bukit" = 15 Al-Hijr and 52 At-Tur, so the original raise-on-conflict crashed the whole alias build; exclusion keeps exact resolution guess-free). Detection is pure — no server. Used by Task 7 (validation via `point_id` + `client.retrieve`) and Task 9 (probes).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_exact.py`:

```python
import json
from pathlib import Path

import pytest

from app.adapters.registry import load_registry
from app.retrieval.exact import (
    ExactDetector,
    build_bukhari_primary,
    build_surah_aliases,
)

ROOT = Path("tests/fixtures/source_truth")


def _resolved(tmp_path):
    cfg = {"sources": [
        {"id": "quran_id", "type": "quran", "adapter": "QuranAdapter",
         "path": "quran-fixture-id.json", "language": "id", "enabled": True},
        {"id": "bukhari", "type": "hadith", "adapter": "BukhariAdapter",
         "path_glob": "hadist/bukhari/bukhari_*.json", "enabled": True},
    ]}
    p = tmp_path / "sources.json"
    p.write_text(json.dumps(cfg), encoding="utf-8")
    return load_registry(p, ROOT)


def _detector(tmp_path):
    resolved = _resolved(tmp_path)
    return ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))


def _ids(matches):
    return [m.source_id for m in matches]


def test_numeric_patterns(tmp_path):
    det = _detector(tmp_path)
    for q in ("QS 2:183", "QS. 2:183", "QS 2 ayat 183", "Surah 2 ayat 183"):
        assert _ids(det.detect(q)) == ["quran:2:183"], q


def test_surah_name_patterns(tmp_path):
    det = _detector(tmp_path)
    for q in ("Al-Baqarah 183", "Al Baqarah ayat 183", "Surah Al-Baqarah 183",
              "sapi 183"):
        assert _ids(det.detect(q)) == ["quran:2:183"], q


def test_surah_arabic_name(tmp_path):
    # Fixture artifact: tests/fixtures store the Arabic surah name reversed
    # ("ةرقبلا"); the real archive stores it correctly ("البقرة", verified
    # 2026-09-02). Assert against the fixture's stored form so the alias path
    # is exercised; real-corpus correctness is checked in test_retrieval_real.
    det = _detector(tmp_path)
    assert _ids(det.detect("ةرقبلا 183")) == ["quran:2:183"]


def test_bukhari_primary_and_suffix_safety(tmp_path):
    det = _detector(tmp_path)
    # Fixture book-1 rows: primary "1" (row-1) and "690b" (row-2) — the adapter
    # derives source_id from the FILE number, so the suffix probe resolves to
    # book-1, not to the in-book "Book 89" string.
    assert _ids(det.detect("HR Bukhari 5")) == []  # fixture has no primary "5"
    assert _ids(det.detect("Bukhari 1")) == ["bukhari:book-1:row-1"]
    assert _ids(det.detect("Hadis Bukhari 1")) == ["bukhari:book-1:row-1"]
    assert _ids(det.detect("Bukhari 690b")) == ["bukhari:book-1:row-2"]
    assert _ids(det.detect("Bukhari 690")) == []  # "690" alone must not match "690b"
    assert _ids(det.detect("Bukhari 690B")) == ["bukhari:book-1:row-2"]


def test_out_of_range_reference_detected_then_dropped_by_validation(tmp_path):
    det = _detector(tmp_path)
    # Detection is pure string->source_id mapping; it cannot know verse totals.
    # Existence filtering is the retriever's job (Task 7, client.retrieve).
    assert _ids(det.detect("QS 2:999")) == ["quran:2:999"]


def test_ambiguous_and_garbage_ignored(tmp_path):
    det = _detector(tmp_path)
    assert det.detect("Bukhari") == []
    assert det.detect("no references here at all") == []


def test_mixed_query_returns_both_kinds(tmp_path):
    det = _detector(tmp_path)
    kinds = {m.kind for m in det.detect("QS 2:183 dan HR Bukhari 1")}
    assert kinds == {"quran_numeric", "bukhari_primary"}


def test_ambiguous_alias_excluded():
    # Deviation 2026-09-02: real corpus shares translation names across surahs
    # ("Bukit" = 15 and 52) — ambiguous names are excluded, never guessed.
    aliases = build_surah_aliases_from_pairs([("Sapi", 2), ("Sapi", 3), ("Sapi", 2)])
    assert "sapi" not in aliases


def test_build_bukhari_primary_shape(tmp_path):
    resolved = _resolved(tmp_path)
    primary = build_bukhari_primary(resolved)
    assert primary["1"] == ["bukhari:book-1:row-1"]
    assert primary["690b"] == ["bukhari:book-1:row-2"]


def test_build_surah_aliases_fixture_values(tmp_path):
    aliases = build_surah_aliases(_resolved(tmp_path))
    assert aliases["al-baqarah"] == 2 and aliases["sapi"] == 2
    assert aliases["ةرقبلا"] == 2  # fixture stores the Arabic name reversed; see note above
```

Implement `build_surah_aliases_from_pairs(pairs)` (used by both the builder and the ambiguity test). Remove the initial confused `test_alias_conflict_raises` draft and keep only this corrected version (renamed `test_ambiguous_alias_excluded` per the 2026-09-02 deviation).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_exact.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.exact'`

- [ ] **Step 3: Implement**

Create `app/retrieval/exact.py`:

```python
import re
from dataclasses import dataclass

from app.adapters.registry import ResolvedSource

KIND_QURAN_NUMERIC = "quran_numeric"
KIND_QURAN_NAME = "quran_surah_name"
KIND_BUKHARI = "bukhari_primary"

# QS 2:183 / QS. 2:183 / QS 2.183 / Q.S 2:183
_NUMERIC_RE = re.compile(r"\bQ\.?\s*S\.?\s*(\d{1,3})\s*[:.]\s*(\d{1,3})\b", re.I)
# QS 2 ayat 183 / Surah 2 ayat 183
_NUMERIC_AYAT_RE = re.compile(
    r"\b(?:Q\.?\s*S\.?|Surah)\s+(\d{1,3})\s+ayat\s+(\d{1,3})\b", re.I
)
# HR Bukhari 5 / Hadis Bukhari 5 / Bukhari 690b  (capture is lowercased after
# matching, exact.py; real references concatenate fields, so never parse the
# suffix as an integer)
_BUKHARI_RE = re.compile(r"\b(?:HR\s+|Hadis\s+)?Bukhari\s+(\d{1,4}[a-z]?)\b", re.I)
# Al-Baqarah 183 / Surah Al-Baqarah ayat 183 — name must hit the alias map
_NAME_RE = re.compile(r"^(?:Surah\s+)?(.+?)\s+(?:ayat\s+)?(\d{1,3})\s*$", re.I)


def _normalize_name(name: str) -> str:
    # Separator is "-" so alias keys render "al-baqarah" (tests assert this
    # exact key; queries with spaces or hyphens normalize to the same key).
    return re.sub(r"[\s\-]+", "-", name.strip().lower())


def build_surah_aliases_from_pairs(pairs) -> dict[str, int]:
    aliases: dict[str, int] = {}
    for name, surah_id in pairs:
        key = _normalize_name(name)
        if key in aliases and aliases[key] != surah_id:
            # Real corpora share translation names across surahs (e.g. the
            # Indonesian "Bukit" covers both 15 Al-Hijr and 52 At-Tur). A name
            # mapping to several surahs is ambiguous and is excluded entirely:
            # exact resolution must never guess between conflicting ids.
            aliases[key] = None
            continue
        aliases.setdefault(key, surah_id)
    return {k: v for k, v in aliases.items() if v is not None}


def build_surah_aliases(resolved: list[ResolvedSource]) -> dict[str, int]:
    pairs = []
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            if doc.source_type != "quran":
                continue
            meta = doc.metadata
            for field in ("surah_name", "surah_translation", "surah_name_ar"):
                value = meta.get(field)
                if isinstance(value, str) and value.strip():
                    pairs.append((value, meta["surah_id"]))
    return build_surah_aliases_from_pairs(pairs)


def build_bukhari_primary(resolved: list[ResolvedSource]) -> dict[str, list[str]]:
    by_ref: dict[str, list[str]] = {}
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            primary = doc.metadata.get("primary_reference")
            if isinstance(primary, str) and primary.strip():
                by_ref.setdefault(primary, []).append(doc.source_id)
    return {ref: sorted(ids) for ref, ids in by_ref.items()}


@dataclass
class ExactMatch:
    source_id: str
    matched_text: str
    kind: str


class ExactDetector:
    def __init__(
        self,
        surah_aliases: dict[str, int],
        bukhari_primary: dict[str, list[str]],
    ):
        self._aliases = {_normalize_name(k): v for k, v in surah_aliases.items()}
        self._bukhari = bukhari_primary

    def detect(self, query: str) -> list[ExactMatch]:
        matches: list[ExactMatch] = []
        numeric = [
            ExactMatch(f"quran:{s}:{v}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_RE.finditer(query)
            for s, v in [m.groups()]
        ]
        numeric += [
            ExactMatch(f"quran:{s}:{v}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_AYAT_RE.finditer(query)
            for s, v in [m.groups()]
        ]
        matches.extend(numeric)

        for m in _BUKHARI_RE.finditer(query):
            ref = m.group(1).lower()
            for sid in self._bukhari.get(ref, []):
                matches.append(ExactMatch(sid, m.group(0), KIND_BUKHARI))

        if not numeric:  # name matching only when no numeric reference present
            for m in _NAME_RE.finditer(query):
                surah = self._aliases.get(_normalize_name(m.group(1)))
                if surah is not None:
                    matches.append(
                        ExactMatch(f"quran:{surah}:{m.group(2)}", m.group(0), KIND_QURAN_NAME)
                    )
        return matches
```

Then finish the ambiguity test against the real helper pair (deviation 2026-09-02: replaced the raise-on-conflict test — real corpus legitimately shares names):

```python
def test_ambiguous_alias_excluded(tmp_path):
    resolved = _resolved(tmp_path)
    # Real corpus (2026-09-02): the Indonesian translation names both surah 15
    # (Al-Hijr) and surah 52 (At-Tur) "Bukit". A name mapping to several surahs
    # is ambiguous and must be excluded -- exact resolution never guesses.
    aliases = build_surah_aliases_from_pairs([("Sapi", 2), ("Sapi", 3), ("Sapi", 2)])
    assert "sapi" not in aliases
    # unique fixture names stay resolvable:
    aliases = build_surah_aliases(resolved)
    assert aliases["al-baqarah"] == 2 and aliases["sapi"] == 2
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_exact.py -v`
Expected: PASS. Notes: fixture `bukhari_1.json` carries primary refs `1` (row-1) and `690b` (row-2); fixture `bukhari_2.json` carries primary `2` — no primary `5` exists in the fixtures, hence the `HR Bukhari 5` → `[]` assertion. `_NAME_RE` anchors `^...$` so plain topical questions ("no references here at all") cannot half-match garbage.

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/exact.py tests/test_exact.py
git commit -m "feat(w3): exact reference detection §18 (numeric, surah-name, bukhari primary, suffix-safe)"
```

---

### Task 5: Dense retriever with per-language routing (`dense.py`)

**Files:**
- Create: `app/retrieval/dense.py`
- Create: `tests/test_dense.py`

**Interfaces:**
- Consumes: `DenseEncoder` protocol incl. `embed_queries` (Task 2); `RetrievalHit`, `ROUTABLE_LANGS` (Task 3); index built by `index_documents` with named vectors `dense_ar/dense_id/dense_en` (W2).
- Produces: `DenseRetriever(client, collection, dense: DenseEncoder)` with `search(query: str, *, lang: str, source_filter: Filter | None = None, limit: int = 10) -> list[RetrievalHit]` (`origin="dense"`, `rank` = position). Raises `ValueError` for `lang ∉ {"ar","id","en"}`. Used by Task 7 (facade) and Task 9 (eval).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dense.py`:

```python
import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents
from app.indexing.normalizer import normalize_sources
from app.retrieval.dense import DenseRetriever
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


@pytest.fixture()
def indexed(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "w3col", _docs(tmp_path), StubDense(), StubSparse())
    return client


def test_unknown_language_raises(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    with pytest.raises(ValueError, match="lang"):
        ret.search("apa itu wudhu", lang="fr")


def test_routes_to_language_named_vector(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    hits = ret.search("Wahai orang-orang yang beriman", lang="id", limit=5)
    assert hits, "expected hits from the fixture index"
    assert all(h.origin == "dense" for h in hits)
    assert [h.rank for h in hits] == list(range(len(hits)))


def test_source_filter_restricts_pool(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    quran_only = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="quran"))])
    hadith_only = Filter(must=[FieldCondition(key="source_type", match=MatchValue(value="hadith"))])
    q_hits = ret.search("amal tergantung niat", lang="id", source_filter=quran_only, limit=10)
    h_hits = ret.search("amal tergantung niat", lang="id", source_filter=hadith_only, limit=10)
    assert all(h.payload["source_type"] == "quran" for h in q_hits)
    assert all(h.payload["source_type"] == "hadith" for h in h_hits)


def test_hit_payload_carries_reference(indexed):
    ret = DenseRetriever(indexed, "w3col", StubDense())
    hits = ret.search("Sesungguhnya setiap amal itu tergantung niatnya", lang="id", limit=3)
    assert hits and {"reference", "source_name", "source_type"} <= set(hits[0].payload)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_dense.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.dense'`

- [ ] **Step 3: Implement**

Create `app/retrieval/dense.py`:

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Filter

from app.indexing.embedding import DenseEncoder
from app.retrieval.base import ROUTABLE_LANGS, RetrievalHit


class DenseRetriever:
    def __init__(self, client: QdrantClient, collection: str, dense: DenseEncoder):
        self._client = client
        self._collection = collection
        self._dense = dense

    def search(
        self,
        query: str,
        *,
        lang: str,
        source_filter: Filter | None = None,
        limit: int = 10,
    ) -> list[RetrievalHit]:
        if lang not in ROUTABLE_LANGS:
            raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")
        response = self._client.query_points(
            collection_name=self._collection,
            using=f"dense_{lang}",
            query=self._dense.embed_queries([query])[0],
            limit=limit,
            query_filter=source_filter,
            with_payload=True,
        )
        return [
            RetrievalHit(
                source_id=point.payload["source_id"],
                score=point.score,
                rank=rank,
                origin="dense",
                payload=dict(point.payload),
            )
            for rank, point in enumerate(response.points)
        ]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_dense.py -v`
Expected: PASS (local mode supports named-vector `query_points`; stub vectors are deterministic, so the quoted fixture texts hit their own documents)

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/dense.py tests/test_dense.py
git commit -m "feat(w3): dense retriever with per-language routing over dense_{lang} named vectors"
```

---

### Task 6: BM25 sparse retriever (`sparse.py`)

**Files:**
- Create: `app/retrieval/sparse.py`
- Create: `tests/test_sparse.py`

**Interfaces:**
- Consumes: `SparseEncoder` protocol + `FastembedBM25`/`StubSparse` (W2; query and document encoding are the same call — Qdrant applies the collection-side `Modifier.IDF`).
- Produces: `BM25Retriever(client, collection, sparse: SparseEncoder)` with the same `search(query, *, lang, source_filter=None, limit=10) -> list[RetrievalHit]` signature as `DenseRetriever` (`origin="sparse"`), loud `ValueError` on bad `lang`. Used by Task 7 and Task 9.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_sparse.py`:

```python
import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents
from app.indexing.normalizer import normalize_sources
from app.retrieval.sparse import BM25Retriever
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


@pytest.fixture()
def indexed(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "w3col", _docs(tmp_path), StubDense(), StubSparse())
    return client


def test_unknown_language_raises(indexed):
    ret = BM25Retriever(indexed, "w3col", StubSparse())
    with pytest.raises(ValueError, match="lang"):
        ret.search("niat", lang="de")


def test_sparse_search_returns_hits_with_ranks(indexed):
    ret = BM25Retriever(indexed, "w3col", StubSparse())
    hits = ret.search("amal niatnya", lang="id", limit=5)
    assert hits
    assert all(h.origin == "sparse" for h in hits)
    assert [h.rank for h in hits] == list(range(len(hits)))
    # StubSparse hashes tokens, so a shared token (niat) must surface doc payloads
    assert all({"reference", "source_type"} <= set(h.payload) for h in hits)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_sparse.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.sparse'`

- [ ] **Step 3: Implement**

Create `app/retrieval/sparse.py`:

```python
from qdrant_client import QdrantClient
from qdrant_client.models import Filter

from app.indexing.embedding import SparseEncoder
from app.retrieval.base import ROUTABLE_LANGS, RetrievalHit


class BM25Retriever:
    def __init__(self, client: QdrantClient, collection: str, sparse: SparseEncoder):
        self._client = client
        self._collection = collection
        self._sparse = sparse

    def search(
        self,
        query: str,
        *,
        lang: str,
        source_filter: Filter | None = None,
        limit: int = 10,
    ) -> list[RetrievalHit]:
        if lang not in ROUTABLE_LANGS:
            raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")
        response = self._client.query_points(
            collection_name=self._collection,
            using=f"sparse_{lang}",
            query=self._sparse.encode([query])[0],
            limit=limit,
            query_filter=source_filter,
            with_payload=True,
        )
        return [
            RetrievalHit(
                source_id=point.payload["source_id"],
                score=point.score,
                rank=rank,
                origin="sparse",
                payload=dict(point.payload),
            )
            for rank, point in enumerate(response.points)
        ]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_sparse.py -v`
Expected: PASS. If local-mode sparse scoring deviates (client-version dependent), keep assertions structural (non-empty, ranks, payload keys) — do not assert score values anywhere.

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/sparse.py tests/test_sparse.py
git commit -m "feat(w3): BM25 sparse retriever over sparse_{lang} named vectors"
```

---

### Task 7: Balanced retriever facade (`balanced.py`, §20 + exact prepend + transformer hook)

**Files:**
- Create: `app/retrieval/balanced.py`
- Create: `tests/test_balanced.py`

**Interfaces:**
- Consumes: `DenseRetriever.search` / `BM25Retriever.search` signatures (Tasks 5–6); `ExactDetector.detect` (Task 4); `RetrievalHit`, `QURAN_POOL=15`, `HADITH_POOL=20` (Task 3); `point_id` + `LANGS` from `app.indexing.indexer` (W2); `detect_language` (Task 3).
- Produces: `BalancedRetriever(client, collection, dense=None, sparse=None, exact=None, *, paths=("dense",), quran_pool=QURAN_POOL, hadith_pool=HADITH_POOL, query_transformer=None)` with `search(query: str, *, lang: str | None = None, top_k: int = 10) -> list[RetrievalHit]`. `query_transformer: Callable[[str, str], tuple[str, str]]` maps `(query, lang) -> (text, lang)` and runs *after* exact detection. Consumed by Task 9 (eval) and W8's API.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_balanced.py`:

```python
import json
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.indexing.indexer import index_documents, point_id
from app.indexing.normalizer import normalize_sources
from app.retrieval.base import HADITH_POOL, QURAN_POOL, RetrievalHit
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from tests.stubs import StubDense, StubSparse

ROOT = Path("tests/fixtures/source_truth")


def _resolved(tmp_path):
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
    return load_registry(p, ROOT)


def _docs(tmp_path):
    return list(normalize_sources(_resolved(tmp_path)))


@pytest.fixture()
def env(tmp_path):
    client = QdrantClient(":memory:")
    index_documents(client, "w3col", _docs(tmp_path), StubDense(), StubSparse())
    resolved = _resolved(tmp_path)
    exact = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    return client, exact


class FakePoolRetriever:
    """Duck-typed single-pool retriever recording calls and returning canned hits."""

    def __init__(self, hits_by_call):
        self.hits_by_call = hits_by_call
        self.calls = []

    def search(self, query, *, lang, source_filter=None, limit=10):
        stype = source_filter.must[0].match.value if source_filter else "any"
        self.calls.append({"query": query, "lang": lang, "stype": stype, "limit": limit})
        return list(self.hits_by_call.get((stype,), []))[:limit]


def _hit(sid, score, origin="dense"):
    return RetrievalHit(source_id=sid, score=score, rank=0, origin=origin, payload={})


def test_pools_use_section20_limits(env):
    client, exact = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:2:183", 0.9)],
                              ("hadith",): [_hit("bukhari:book-1:row-1", 0.8)]})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    ret.search("niat", lang="id")
    limits = {c["stype"]: c["limit"] for c in fake.calls}
    assert limits == {"quran": QURAN_POOL, "hadith": HADITH_POOL}
    assert all(c["lang"] == "id" for c in fake.calls)


def test_exact_hits_prepend_and_validate(env):
    client, exact = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)],
                              ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=exact, paths=("dense",))
    hits = ret.search("QS 2:183", lang="id", top_k=10)
    assert hits[0].source_id == "quran:2:183" and hits[0].origin == "exact"
    assert hits[0].rank == 0
    assert hits[1].source_id == "quran:1:1"


def test_exact_candidates_missing_from_index_dropped(env):
    client, exact = env

    class FakeDetector:
        @staticmethod
        def detect(query):
            return [type("M", (), {"source_id": "quran:114:999", "kind": "x", "matched_text": "q"})()]

    # Detector proposes a point that does not exist in the fixture index -> dropped.
    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=FakeDetector(), paths=("dense",))
    assert ret.search("Al-Baqarah 999", lang="id") == []


def test_dedupe_by_source_id_keeps_first(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9), _hit("quran:1:1", 0.5)],
                              ("hadith",): [_hit("quran:1:1", 0.7), _hit("bukhari:book-1:row-1", 0.6)]})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    hits = ret.search("niat", lang="id", top_k=10)
    ids = [h.source_id for h in hits]
    assert len(ids) == len(set(ids)) == 2


def test_dense_sparse_alternating_merge(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9), _hit("q:2", 0.8)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [_hit("s:1", 12.0), _hit("s:2", 11.0)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"))
    hits = ret.search("niat", lang="id", top_k=10)
    assert [h.source_id for h in hits] == ["q:1", "s:1", "q:2", "s:2"]


def test_transformer_applied_after_exact_detection(env):
    client, exact = env
    seen = {}

    def transformer(query, lang):
        seen["args"] = (query, lang)
        return query.replace("ما الوضوء", "wudhu"), "en"

    fake = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, exact=exact,
                            paths=("dense",), query_transformer=transformer)
    hits = ret.search("QS 2:183 ما الوضوء", lang="ar")
    assert seen["args"] == ("QS 2:183 ما الوضوء", "ar")  # exact saw the original text
    assert fake.calls[0]["query"] == "QS 2:183 wudhu"    # pools saw the transformed text
    assert fake.calls[0]["lang"] == "en"
    assert hits[0].origin == "exact"


def test_lang_detection_fallback_and_default_paths(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    assert ret.search("Bagaimana cara wudhu?") == []  # lang auto-detected (no detector arg)
    assert {c["lang"] for c in fake.calls} == {"id"}


def test_invalid_paths_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="paths"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("bm25",))
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_balanced.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.retrieval.balanced'`

- [ ] **Step 3: Implement**

Create `app/retrieval/balanced.py`:

```python
from collections.abc import Callable
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.indexing.indexer import LANGS, point_id
from app.retrieval.base import HADITH_POOL, QURAN_POOL, ROUTABLE_LANGS, RetrievalHit
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector
from app.retrieval.language import detect_language
from app.retrieval.sparse import BM25Retriever

QURAN_TYPE = "quran"
HADITH_TYPE = "hadith"


def _source_filter(source_type: str) -> Filter:
    return Filter(must=[FieldCondition(key="source_type", match=MatchValue(value=source_type))])


def _interleave(a: list[RetrievalHit], b: list[RetrievalHit]) -> list[RetrievalHit]:
    out: list[RetrievalHit] = []
    for i in range(max(len(a), len(b))):
        if i < len(a):
            out.append(a[i])
        if i < len(b):
            out.append(b[i])
    return out


class BalancedRetriever:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        dense: Optional[DenseRetriever] = None,
        sparse: Optional[BM25Retriever] = None,
        exact: Optional[ExactDetector] = None,
        *,
        paths: tuple[str, ...] = ("dense",),
        quran_pool: int = QURAN_POOL,
        hadith_pool: int = HADITH_POOL,
        query_transformer: Optional[Callable[[str, str], tuple[str, str]]] = None,
    ):
        if not paths or any(p not in ("dense", "sparse") for p in paths):
            raise ValueError(f"paths must be a non-empty subset of ('dense','sparse'), got {paths!r}")
        if "dense" in paths and dense is None:
            raise ValueError("paths includes 'dense' but no DenseRetriever was provided")
        if "sparse" in paths and sparse is None:
            raise ValueError("paths includes 'sparse' but no BM25Retriever was provided")
        self._client = client
        self._collection = collection
        self._dense = dense
        self._sparse = sparse
        self._exact = exact
        self._paths = tuple(paths)
        self._pools = {QURAN_TYPE: quran_pool, HADITH_TYPE: hadith_pool}
        self._transformer = query_transformer

    def search(
        self,
        query: str,
        *,
        lang: Optional[str] = None,
        top_k: int = 10,
    ) -> list[RetrievalHit]:
        lang = lang or detect_language(query)
        if lang not in ROUTABLE_LANGS:
            raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")

        hits: list[RetrievalHit] = []
        if self._exact is not None:
            for match in self._exact.detect(query):
                records = self._client.retrieve(
                    self._collection, ids=[point_id(match.source_id)], with_payload=True
                )
                for record in records:
                    hits.append(
                        RetrievalHit(
                            source_id=match.source_id, score=1.0, rank=0,
                            origin="exact", payload=dict(record.payload),
                        )
                    )

        text = query
        if self._transformer is not None:
            text, lang = self._transformer(query, lang)

        dense_ranked: list[RetrievalHit] = []
        sparse_ranked: list[RetrievalHit] = []
        for stype, pool in self._pools.items():
            pool_filter = _source_filter(stype)
            if "dense" in self._paths:
                dense_ranked.extend(
                    self._dense.search(text, lang=lang, source_filter=pool_filter, limit=pool)
                )
            if "sparse" in self._paths:
                sparse_ranked.extend(
                    self._sparse.search(text, lang=lang, source_filter=pool_filter, limit=pool)
                )
        dense_ranked.sort(key=lambda h: h.score, reverse=True)
        sparse_ranked.sort(key=lambda h: h.score, reverse=True)

        if "sparse" in self._paths and "dense" in self._paths:
            merged = _interleave(dense_ranked, sparse_ranked)
        elif "sparse" in self._paths:
            merged = sparse_ranked
        else:
            merged = dense_ranked

        seen: set[str] = {h.source_id for h in hits}  # exact hits own their slot
        final: list[RetrievalHit] = list(hits)  # exact hits first
        for hit in merged:
            if hit.source_id not in seen:
                seen.add(hit.source_id)
                final.append(hit)
        for rank, hit in enumerate(final[:top_k]):
            hit.rank = rank
        return final[:top_k]
```

Note: `LANGS` is imported for the guard symmetry with the index; `ROUTABLE_LANGS` and `LANGS` hold the same values — use `ROUTABLE_LANGS` and drop the unused `LANGS` import if the linter flags it.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_balanced.py tests/test_dense.py tests/test_sparse.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/retrieval/balanced.py tests/test_balanced.py
git commit -m "feat(w3): BalancedRetriever facade (§20 pools, exact prepend, transformer hook, dedupe)"
```

---

### Task 8: Reference probe set (`evaluation/reference_queries.json`)

**Files:**
- Create: `evaluation/reference_queries.json`
- Create: `tests/test_reference_queries.py`

**Interfaces:**
- Produces: probe list consumed by `scripts/evaluate_retrieval.py` (Task 9). Schema: `{"id", "query", "expected_source_id", "kind", "negative"}` where `negative: true` probes expect **no** match. All positive `expected_source_id`s must exist in the real archive (validated here).

- [ ] **Step 1: Write the failing test**

Create `tests/test_reference_queries.py`:

```python
import json
from pathlib import Path

from app.adapters.bukhari import BukhariAdapter
from app.adapters.quran import QuranAdapter

PROBES = json.loads(Path("evaluation/reference_queries.json").read_text(encoding="utf-8"))


def test_probe_schema():
    for p in PROBES:
        assert p["id"] and p["query"] and p["kind"] in (
            "quran_numeric", "quran_surah_name", "bukhari_primary", "negative",
        )
        assert isinstance(p["negative"], bool)
        if p["negative"]:
            assert p["expected_source_id"] == ""
        else:
            assert p["expected_source_id"]


def test_probe_expected_ids_exist_in_corpus():
    corpus_ids: set[str] = set()
    for lang in ("id", "en"):
        path = Path(f"source_truth/quran-uthmani-{lang}.json")
        corpus_ids.update(d.source_id for d in QuranAdapter(language=lang).iter_documents(path))
    corpus_ids.update(
        d.source_id for d in BukhariAdapter().iter_documents(Path("source_truth/hadist/bukhari"))
    )
    for p in PROBES:
        if p["expected_source_id"]:
            assert p["expected_source_id"] in corpus_ids, p["id"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_reference_queries.py -v`
Expected: FAIL — `FileNotFoundError: evaluation/reference_queries.json`

- [ ] **Step 3: Create the probe file**

The two Bukhari probe targets were verified against the real archive with the
adapter itself (`BukhariAdapter().iter_documents` over all 7,277 docs):
primary `"5"` → `bukhari:book-1:row-5`, primary `"690b"` → `bukhari:book-10:row-85`.
`quran:2:183` exists in both Quran files (also asserted by `test_golden_set.py`).
Create `evaluation/reference_queries.json`:

```json
[
  {"id": "R01", "query": "QS 2:183", "expected_source_id": "quran:2:183", "kind": "quran_numeric", "negative": false},
  {"id": "R02", "query": "QS. 2:183", "expected_source_id": "quran:2:183", "kind": "quran_numeric", "negative": false},
  {"id": "R03", "query": "QS 2 ayat 183", "expected_source_id": "quran:2:183", "kind": "quran_numeric", "negative": false},
  {"id": "R04", "query": "Al-Baqarah 183", "expected_source_id": "quran:2:183", "kind": "quran_surah_name", "negative": false},
  {"id": "R05", "query": "Surah Al-Baqarah ayat 183", "expected_source_id": "quran:2:183", "kind": "quran_surah_name", "negative": false},
  {"id": "R06", "query": "البقرة 183", "expected_source_id": "quran:2:183", "kind": "quran_surah_name", "negative": false},
  {"id": "R07", "query": "HR Bukhari 5", "expected_source_id": "bukhari:book-1:row-5", "kind": "bukhari_primary", "negative": false},
  {"id": "R08", "query": "Bukhari 1", "expected_source_id": "bukhari:book-1:row-1", "kind": "bukhari_primary", "negative": false},
  {"id": "R09", "query": "Bukhari 690b", "expected_source_id": "bukhari:book-10:row-85", "kind": "bukhari_primary", "negative": false},
  {"id": "R10", "query": "QS 2:999", "expected_source_id": "", "kind": "negative", "negative": true},
  {"id": "R11", "query": "Bukhari", "expected_source_id": "", "kind": "negative", "negative": true}
]
```

Note the probe semantics: a *negative* probe passes when **validation resolves
nothing** — `QS 2:999` is legitimately detected as a candidate (pure string
mapping) but must resolve to zero index points.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_reference_queries.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add evaluation/reference_queries.json tests/test_reference_queries.py
git commit -m "feat(w3): exact-reference probe set (v1 F6) with corpus validation test"
```

---

### Task 9: Eval harness CLI (`scripts/evaluate_retrieval.py`)

**Files:**
- Create: `scripts/evaluate_retrieval.py`
- Create: `tests/test_evaluate_cli.py`

**Interfaces:**
- Consumes: `BalancedRetriever` (Task 7); `mrr`, `hit_rate`, `precision_at_k`, `ndcg_at_k`, `recall_at_k`, `exact_reference_accuracy` (Task 1); probe file (Task 8); `build_surah_aliases`/`build_bukhari_primary` (Task 4); `load_registry` (W1); `STDense`/`FastembedBM25` (W2).
- Produces: importable `mean(values)`, `aggregate_by_language(rows, top_k)`, `run_retrieval_eval(...)`, `run_probe_eval(...)`, `main(argv) -> int` (W2 CLI pattern). Outputs three UTF-8 CSVs `evaluation/results/YYYY-MM-DD-w3-baseline-{summary,per-question,exact-ref}.csv` + ASCII console summary.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_evaluate_cli.py`:

```python
import json
from pathlib import Path

import pytest

from scripts.evaluate_retrieval import aggregate_by_language, main, mean


def test_mean_empty_is_zero():
    assert mean([]) == 0.0
    assert mean([0.5, 1.0]) == 0.75


def _row(qid, lang, retrieved, grades):
    return {
        "id": qid, "language": lang, "retrieved": retrieved,
        "expected": ["quran:2:183"], "grades": grades,
    }


def test_aggregate_by_language_metrics():
    rows = [
        _row("Q01", "id", ["quran:2:183", "bukhari:book-4:row-6"], {"quran:2:183": 3}),
        _row("Q03", "en", ["bukhari:book-4:row-6"], {"quran:2:183": 3}),
    ]
    agg = aggregate_by_language(rows, top_k=10)
    assert set(agg) == {"id", "en"}
    id_row = agg["id"]
    assert id_row["recall@10"] == 1.0 and id_row["mrr@10"] == 1.0
    assert id_row["hit_rate@10"] == 1.0 and id_row["precision@5"] == 0.2
    assert 0.0 < id_row["ndcg@10"] <= 1.0
    assert agg["en"]["recall@10"] == 0.0


def test_main_rejects_unknown_mode():
    with pytest.raises(SystemExit) as exc:
        main(["--mode", "fused"])
    assert exc.value.code == 2  # argparse error exit code


def test_main_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    assert "mode" in capsys.readouterr().out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_evaluate_cli.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.evaluate_retrieval'`

- [ ] **Step 3: Implement**

Create `scripts/evaluate_retrieval.py`:

```python
import argparse
import csv
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.indexing.embedding import FastembedBM25, STDense
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from app.retrieval.sparse import BM25Retriever
from evaluation.metrics import (
    exact_reference_accuracy,
    hit_rate,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v2"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_OUT_DIR = "evaluation/results"
DEFAULT_TOP_K = 10
MODES = ("dense", "sparse", "dense+sparse")

METRIC_NAMES = ("recall@5", "recall@10", "mrr@10", "ndcg@10", "hit_rate@10", "precision@5")


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _score_row(retrieved: list[str], expected: list[str], grades: dict, top_k: int) -> dict:
    return {
        "recall@5": recall_at_k(retrieved, expected, 5),
        "recall@10": recall_at_k(retrieved, expected, top_k),
        "mrr@10": mrr(retrieved, expected, top_k),
        "ndcg@10": ndcg_at_k(retrieved, grades, top_k),
        "hit_rate@10": hit_rate(retrieved, expected, top_k),
        "precision@5": precision_at_k(retrieved, expected, 5),
    }


def aggregate_by_language(rows: list[dict], top_k: int = DEFAULT_TOP_K) -> dict[str, dict]:
    agg: dict[str, dict] = {}
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        scored = [_score_row(r["retrieved"], r["expected"], r["grades"], top_k) for r in subset]
        agg[lang] = {name: mean([s[name] for s in scored]) for name in METRIC_NAMES}
        agg[lang]["questions"] = len(subset)
    return agg


def build_retriever(client: QdrantClient, collection: str, mode: str) -> BalancedRetriever:
    root, config = Path(DEFAULT_SOURCE_ROOT), Path(DEFAULT_CONFIG)
    resolved = load_registry(config, root)
    dense = STDense() if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    exact = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense) if dense else None,
        sparse=BM25Retriever(client, collection, sparse) if sparse else None,
        exact=exact,
        paths=tuple(mode.split("+")),
    )


def run_retrieval_eval(client: QdrantClient, collection: str, mode: str, top_k: int) -> tuple[list[dict], int]:
    questions = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
    retriever = build_retriever(client, collection, mode)
    rows: list[dict] = []
    skipped = 0
    for q in questions:
        if not q["expected"]:
            skipped += 1
            continue
        hits = retriever.search(q["question"], lang=q["language"], top_k=top_k)
        rows.append({
            "id": q["id"], "language": q["language"],
            "question": q["question"],
            "retrieved": [h.source_id for h in hits],
            "expected": q["expected"], "grades": q["grades"],
        })
    return rows, skipped


def run_probe_eval(client: QdrantClient, collection: str) -> list[dict]:
    probes = json.loads(Path("evaluation/reference_queries.json").read_text(encoding="utf-8"))
    root, config = Path(DEFAULT_SOURCE_ROOT), Path(DEFAULT_CONFIG)
    resolved = load_registry(config, root)
    detector = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    from app.indexing.indexer import point_id

    results = []
    for probe in probes:
        matches = {m.source_id for m in detector.detect(probe["query"])}
        resolved_ids = set()
        for sid in matches:
            if client.retrieve(collection, ids=[point_id(sid)], with_payload=False):
                resolved_ids.add(sid)
        positive = not probe["negative"]
        detected = (probe["expected_source_id"] in matches) if positive else bool(matches)
        validated = (probe["expected_source_id"] in resolved_ids) if positive else not resolved_ids
        results.append({**probe, "detected": detected, "validated": validated})
    return results


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Week 3 retrieval baseline evaluation (§27)")
    parser.add_argument("--mode", choices=MODES, default="dense")
    parser.add_argument("--url", default=os.environ.get("QDRANT_URL", DEFAULT_URL))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    try:
        client = QdrantClient(url=args.url, timeout=5)
    except (ApiException, OSError) as exc:
        print(f"[eval] ERROR: cannot connect to Qdrant at {args.url} ({type(exc).__name__})")
        return 1

    rows, skipped = run_retrieval_eval(client, args.collection, args.mode, args.top_k)
    probes = run_probe_eval(client, args.collection)
    agg = aggregate_by_language(rows, top_k=args.top_k)
    tag = date.today().isoformat()
    slug = args.mode.replace("+", "-")

    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-summary.csv",
        ["language", "questions", *METRIC_NAMES],
        [{"language": lang, **vals} for lang, vals in agg.items()],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-per-question.csv",
        ["id", "language", "retrieved", "expected", *METRIC_NAMES],
        [
            {"id": r["id"], "language": r["language"],
             "retrieved": " ".join(r["retrieved"]), "expected": " ".join(r["expected"]),
             **_score_row(r["retrieved"], r["expected"], r["grades"], args.top_k)}
            for r in rows
        ],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-exact-ref.csv",
        ["id", "query", "expected_source_id", "detected", "validated"],
        [{k: p[k] for k in ("id", "query", "expected_source_id", "detected", "validated")}
         for p in probes],
    )

    print(f"[eval] mode={args.mode} collection={args.collection} questions={len(rows)} "
          f"skipped_no_answer={skipped} (refusal/out-of-scope -> W7)")
    for lang, vals in agg.items():
        print(f"[eval] {lang}: recall@10={vals['recall@10']:.3f} ndcg@10={vals['ndcg@10']:.3f} "
              f"mrr@10={vals['mrr@10']:.3f} questions={vals['questions']}")
    positives = [p["detected"] for p in probes if not p["negative"]]
    print(f"[eval] exact-ref detection-only (positive probes)={exact_reference_accuracy(positives):.3f} "
          f"validated (all probes)={exact_reference_accuracy([p['validated'] for p in probes]):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

Notes: `questions.json` is read with `encoding="utf-8"` (Arabic text); console lines are ASCII-only by construction; `main` returns `2` for bad `--mode` (argparse default), `1` for connection failures.

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_evaluate_cli.py -v`
Expected: PASS

- [ ] **Step 5: Full fast suite**

Run: `uv run pytest -v`
Expected: all PASS, 8+ skipped (slow-gated); no model downloads occurred.

- [ ] **Step 6: Commit**

```bash
git add scripts/evaluate_retrieval.py tests/test_evaluate_cli.py
git commit -m "feat(w3): retrieval eval CLI (per-language §27 metrics, exact-ref probes, CSV artifacts)"
```

---

### Task 10: Real-index smoke, baseline run, report, plan tick

**Files:**
- Create: `tests/test_retrieval_real.py`
- Create: `docs/superpowers/reports/2026-09-02-week3-retrieval-report.md`
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (tick Tasks 3.1–3.5)

**Interfaces:**
- Consumes: everything above; the real Qdrant server at `http://localhost:6333` with collection `islamic-sources-v2` (13,513 points, built in W2).

- [ ] **Step 1: Write the slow smoke test**

Create `tests/test_retrieval_real.py`:

```python
import os
from pathlib import Path

import pytest
from qdrant_client import QdrantClient

from app.adapters.registry import load_registry
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases

pytestmark = pytest.mark.slow
COLLECTION = "islamic-sources-v2"


@pytest.fixture(scope="module")
def client():
    try:
        c = QdrantClient(url="http://localhost:6333", timeout=5)
        if not c.collection_exists(COLLECTION):
            pytest.skip(f"{COLLECTION} not found on server")
        return c
    except Exception as exc:  # noqa: BLE001 - server-down is a skip, not a failure
        pytest.skip(f"Qdrant server unreachable: {exc}")


def test_exact_detection_validates_against_real_index(client):
    resolved = load_registry(Path("config/sources.json"), Path("source_truth"))
    detector = ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))
    matches = detector.detect("QS 2:183")
    assert [m.source_id for m in matches] == ["quran:2:183"]
    # Real archive stores Arabic names correctly (unlike the fixture artifact):
    assert [m.source_id for m in detector.detect("البقرة 183")] == ["quran:2:183"]
    assert [m.source_id for m in detector.detect("HR Bukhari 5")] == ["bukhari:book-1:row-5"]
    assert [m.source_id for m in detector.detect("Bukhari 690b")] == ["bukhari:book-10:row-85"]
    from app.indexing.indexer import point_id
    records = client.retrieve(COLLECTION, ids=[point_id("quran:2:183")], with_payload=True)
    assert records and records[0].payload["source_type"] == "quran"


def test_routed_dense_search_returns_hits(client):
    from app.retrieval.balanced import BalancedRetriever
    from app.retrieval.dense import DenseRetriever
    from app.indexing.embedding import STDense

    retriever = BalancedRetriever(
        client, COLLECTION, dense=DenseRetriever(client, COLLECTION, STDense()),
        paths=("dense",),
    )
    hits = retriever.search("Bagaimana tata cara puasa di bulan Ramadhan?", lang="id", top_k=5)
    assert hits and all(h.payload.get("reference") for h in hits)
```

- [ ] **Step 2: Run the full suites**

Run: `uv run pytest -v` then `$env:RUN_SLOW='1'; uv run pytest tests/test_retrieval_real.py -v; Remove-Item Env:RUN_SLOW`
Expected: fast suite PASS; slow smoke PASS against the real server (skip, not fail, if the server is down — report the skip).

- [ ] **Step 3: Run the baseline eval**

Run (server up): `uv run python scripts/evaluate_retrieval.py`
Expected: exit 0; console summary shows per-language rows (id/en/ar) and exact-ref accuracies; three CSVs written to `evaluation/results/` with today's date. Review the CSVs — the Arabic row is the **direct-ar baseline** the W4 translation experiment will be compared against; record notable numbers in the report.

- [ ] **Step 4: Commit artifacts + smoke test**

```bash
git add tests/test_retrieval_real.py evaluation/results/
git commit -m "test(w3): real-index retrieval smoke + committed baseline CSVs"
```

- [ ] **Step 5: Write the week report**

Create `docs/superpowers/reports/2026-09-02-week3-retrieval-report.md` following the house style of `2026-08-31-week2-normalization-index.md`: What we did (components + commit list from `git log --oneline`), Results (fast/slow suite counts, baseline per-language table from the summary CSV, exact-ref accuracy), Findings (numbered, evidence-backed — expect the direct-ar row to be weakest; note v1 F3/F5 comparisons where relevant), Decisions, Next: Week 4 (intent classifier, ID–AR synonyms feeding sparse only, query expansion, routing A/B, the Arabic translation experiment via the transformer hook).

- [ ] **Step 6: Tick the 8-week plan + commit**

In `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` change Tasks 3.1–3.5 checkboxes to `- [x]`. Commit:

```bash
git add docs/superpowers/reports/2026-09-02-week3-retrieval-report.md docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md
git commit -m "docs(w3): week 3 retrieval report + plan checkboxes"
```

- [ ] **Step 7: Read-only contract check**

Run: `git status --short source_truth/`
Expected: empty output.
