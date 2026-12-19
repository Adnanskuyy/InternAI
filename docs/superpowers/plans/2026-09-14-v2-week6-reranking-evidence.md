# Week 6 Reranking & Evidence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** RRF fusion inside `BalancedRetriever`, a §21 Evidence Object in the conversation pipeline, and a v1-ported opt-in cross-encoder reranker measured 4-way against the dense baseline.

**Architecture:** `BalancedRetriever` gains `rrf_k`/`fusion` kwargs (RRF replaces naive interleave when both paths active; exact hits stay pinned). New `app/rag/evidence.py` builds `Evidence` records from final hits inside `ConversationPipeline` (`TurnResult.evidences`). v1's `CrossEncoderReranker` + `RerankedRetriever` are ported nearly verbatim, opt-in only. `scripts/evaluate_retrieval.py` gains `--fusion`/`--rerank` flags for the 4-way A/B/C/D matrix (dense / sparse / RRF / RRF+rerank) on the graded golden set.

**Tech Stack:** Python 3.13, qdrant-client, sentence-transformers (already a dependency), pytest via `uv run pytest`.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-09-14-v2-week6-reranking-evidence-design.md`
- `source_truth/` is read-only; never modified.
- No LLM-generated religious text.
- Fast tests must require NO network access and NO model download — fake rerankers only; real model runs are manual/slow.
- Dense remains the default retriever until a rerank/fusion configuration beats it on graded nDCG@10 (v1 guardrail).
- Default `BalancedRetriever(paths=("dense",))` behavior must stay byte-identical to W5.
- Every task ends with a testable deliverable and a commit; run `uv run pytest tests/<file>.py -v` per task; full fast suite `uv run pytest -m "not slow"` before the report task.

---

### Task 1: RRF fusion in `BalancedRetriever` (Task 6.1)

**Files:**
- Modify: `app/retrieval/balanced.py`
- Test: `tests/test_balanced.py`

**Interfaces:**
- Consumes: existing `BalancedRetriever.__init__(client, collection, dense, sparse, exact, *, paths, quran_pool, hadith_pool, kitab_pool, query_transformer, sparse_query_transformer)` and `RetrievalHit(source_id, score, rank, origin, payload)`.
- Produces: new kwargs `rrf_k: int = 60`, `fusion: str | None = None` (None | "rrf" | "interleave"); module function `_rrf_fuse(lists: list[list[RetrievalHit]], k: int) -> list[RetrievalHit]`. Task 4's eval CLI passes `fusion=` through `build_retriever`.

- [ ] **Step 1: Update the legacy-merge test to pin the old behavior explicitly, add RRF tests**

In `tests/test_balanced.py`, change `test_dense_sparse_alternating_merge` to opt into interleave:

```python
def test_dense_sparse_alternating_merge(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9), _hit("q:2", 0.8)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [_hit("s:1", 12.0), _hit("s:2", 11.0)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), fusion="interleave")
    hits = ret.search("niat", lang="id", top_k=10)
    assert [h.source_id for h in hits] == ["q:1", "s:1", "q:2", "s:2"]
```

Add these tests:

```python
def test_rrf_fuse_sums_reciprocal_ranks():
    from app.retrieval.balanced import _rrf_fuse

    fused = _rrf_fuse([[_hit("a", 0.9), _hit("b", 0.8)], [_hit("b", 12.0), _hit("c", 11.0)]], 60)
    # a: 1/(60+1); b: 1/(60+1) + 1/(60+2); c: 1/(60+2)
    by_id = {h.source_id: h.score for h in fused}
    assert by_id["b"] == pytest.approx(1 / 61 + 1 / 62)
    assert by_id["a"] == pytest.approx(1 / 61)
    assert by_id["c"] == pytest.approx(1 / 62)
    assert [h.source_id for h in fused] == ["b", "a", "c"]


def test_rrf_fuse_tie_breaks_stable_by_source_id():
    from app.retrieval.balanced import _rrf_fuse

    fused = _rrf_fuse([[_hit("z", 0.9)], [_hit("a", 12.0)]], 60)
    assert [h.source_id for h in fused] == ["a", "z"]  # same score -> source_id asc


def test_rrf_is_default_fusion_for_both_paths(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9), _hit("q:2", 0.8)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [_hit("q:2", 12.0)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse, paths=("dense", "sparse"))
    hits = ret.search("niat", lang="id", top_k=10)
    # q:2 seen by both paths: 1/61 + 1/61 > q:1's 1/61 -> q:2 first; fused scores replace raw scores
    assert [h.source_id for h in hits] == ["q:2", "q:1"]
    assert hits[0].score == pytest.approx(1 / 61 + 1 / 61)


def test_rrf_respects_rrf_k(env):
    client, _ = env
    dense = FakePoolRetriever({("quran",): [_hit("q:1", 0.9)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), rrf_k=5)
    hits = ret.search("niat", lang="id", top_k=10)
    assert hits[0].score == pytest.approx(1 / 6)


def test_rrf_exact_hits_pinned_and_excluded_from_fusion(env):
    client, exact = env
    dense = FakePoolRetriever({("quran",): [_hit("quran:1:1", 0.9)], ("hadith",): []})
    sparse = FakePoolRetriever({("quran",): [], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=dense, sparse=sparse,
                            paths=("dense", "sparse"), exact=exact)
    hits = ret.search("QS 2:183", lang="id", top_k=10)
    assert hits[0].source_id == "quran:2:183" and hits[0].origin == "exact" and hits[0].rank == 0
    assert hits[1].source_id == "quran:1:1"
    assert hits[1].score == pytest.approx(1 / 61)  # dense rank 1 in its path list


def test_fusion_rrf_with_single_path_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="fusion"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",),
                          fusion="rrf")


def test_fusion_invalid_value_rejected(env):
    client, _ = env
    with pytest.raises(ValueError, match="fusion"):
        BalancedRetriever(client, "w3col", dense=FakePoolRetriever({}), paths=("dense",),
                          fusion="bogus")


def test_dense_only_default_behavior_unchanged(env):
    client, _ = env
    fake = FakePoolRetriever({("quran",): [_hit("q:1", 0.9)], ("hadith",): []})
    ret = BalancedRetriever(client, "w3col", dense=fake, paths=("dense",))
    hits = ret.search("niat", lang="id", top_k=10)
    assert [h.source_id for h in hits] == ["q:1"]
    assert hits[0].score == 0.9  # raw scores, not fused
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_balanced.py -v`
Expected: FAIL with `TypeError: __init__() got an unexpected keyword argument 'fusion'` (and `ImportError: cannot import name '_rrf_fuse'`).

- [ ] **Step 3: Implement RRF in `balanced.py`**

Changes to `app/retrieval/balanced.py`:

```python
def _rrf_fuse(lists: list[list[RetrievalHit]], k: int) -> list[RetrievalHit]:
    scores: dict[str, float] = {}
    first: dict[str, RetrievalHit] = {}
    for lst in lists:
        for rank, hit in enumerate(lst, start=1):
            scores[hit.source_id] = scores.get(hit.source_id, 0.0) + 1.0 / (k + rank)
            first.setdefault(hit.source_id, hit)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        RetrievalHit(source_id=sid, score=score, rank=0,
                     origin=first[sid].origin, payload=dict(first[sid].payload))
        for sid, score in ordered
    ]
```

In `__init__`, add params after `sparse_query_transformer`:

```python
        rrf_k: int = 60,
        fusion: Optional[str] = None,
```

Add validation after the existing `paths` checks:

```python
        if fusion not in (None, "rrf", "interleave"):
            raise ValueError(f"fusion must be None, 'rrf', or 'interleave', got {fusion!r}")
        if fusion == "rrf" and not ("dense" in paths and "sparse" in paths):
            raise ValueError("fusion='rrf' requires both 'dense' and 'sparse' paths")
```

Store: `self._rrf_k = rrf_k` and `self._fusion = fusion or ("rrf" if "sparse" in paths and "dense" in paths else None)`.

Replace the merge block at the end of `search`:

```python
        if len(dense_ranked) and len(sparse_ranked) and self._fusion == "rrf":
            merged = _rrf_fuse([dense_ranked, sparse_ranked], self._rrf_k)
        elif "sparse" in self._paths and "dense" in self._paths:
            merged = _interleave(dense_ranked, sparse_ranked)
        elif "sparse" in self._paths:
            merged = sparse_ranked
        else:
            merged = dense_ranked
```

Note: `dense_ranked`/`sparse_ranked` are already sorted across pools by the existing code; RRF consumes the two path lists after sorting. Rank indices inside `_rrf_fuse` are 1-based per path list (standard RRF).

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_balanced.py -v`
Expected: PASS (all, including pre-existing tests).

- [ ] **Step 5: Run the W5 suite to confirm no regression**

Run: `uv run pytest tests/test_context_pipeline.py tests/test_context_metrics.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/retrieval/balanced.py tests/test_balanced.py
git commit -m "feat(w6): RRF fusion in BalancedRetriever with interleave legacy mode"
```

---

### Task 2: Evidence Object (Task 6.2)

**Files:**
- Create: `app/rag/evidence.py`
- Modify: `app/context/pipeline.py`
- Test: `tests/test_evidence.py`, `tests/test_context_pipeline.py`

**Interfaces:**
- Consumes: `RetrievalHit.payload` (full `NormalizedDocument.model_dump()`: `source_id`, `source_type`, `source_name`, `reference`, `arabic`, `indonesian`, `english`, `search_text`, `raw_locator`, `metadata` — written by `app/indexing/indexer.py:121`); `ConversationPipeline.MAX_EVIDENCE_IDS`.
- Produces: `Evidence` dataclass and `build_evidences(hits: list[RetrievalHit], *, limit: int = 10) -> list[Evidence]`; new `TurnResult.evidences: list[Evidence]`. Task 6 (W8 API) will rely on `evidences`.

- [ ] **Step 1: Write the failing evidence tests**

Create `tests/test_evidence.py`:

```python
from app.rag.evidence import Evidence, build_evidences
from app.retrieval.base import RetrievalHit


def _hit(source_id, score=0.9, payload=None):
    return RetrievalHit(source_id=source_id, score=score, rank=0, origin="dense",
                        payload=payload if payload is not None else {})


def test_build_evidences_maps_full_payload():
    hits = [_hit("quran:2:183", 0.94, {
        "source_id": "quran:2:183", "source_type": "quran",
        "source_name": "Al-Quran", "reference": "QS. Al-Baqarah[2]:183",
        "arabic": "يَا أَيُّهَا", "indonesian": "Wahai orang beriman",
        "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183},
    })]
    ev = build_evidences(hits)
    assert len(ev) == 1
    e = ev[0]
    assert isinstance(e, Evidence)
    assert e.evidence_id == "EV-001"
    assert e.source_id == "quran:2:183" and e.source_type == "quran"
    assert e.source_name == "Al-Quran" and e.reference == "QS. Al-Baqarah[2]:183"
    assert e.arabic == "يَا أَيُّهَا" and e.indonesian == "Wahai orang beriman"
    assert e.score == 0.94
    assert e.raw_locator == {"file": "quran-uthmani-id.json", "surah_id": 2, "verse_id": 183}


def test_build_evidences_indonesian_falls_back_english():
    hits = [_hit("quran:1:1", payload={"indonesian": "", "english": "In the name of Allah"})]
    assert build_evidences(hits)[0].indonesian == "In the name of Allah"


def test_build_evidences_missing_fields_default_empty():
    ev = build_evidences([_hit("x:1")])
    e = ev[0]
    assert e.source_id == "x:1" and e.source_type == "" and e.source_name == ""
    assert e.reference == "" and e.arabic == "" and e.indonesian == ""
    assert e.raw_locator == {}


def test_build_evidences_assigns_ids_after_truncation():
    hits = [_hit(f"s:{i}", payload={"source_id": f"s:{i}"}) for i in range(12)]
    ev = build_evidences(hits, limit=10)
    assert len(ev) == 10
    assert [e.evidence_id for e in ev] == [f"EV-{i:03d}" for i in range(1, 11)]
    assert ev[-1].source_id == "s:9"


def test_bukhari_payload_keeps_row_no_locator():
    hits = [_hit("bukhari:book-1:row-1", payload={
        "source_id": "bukhari:book-1:row-1", "source_type": "hadith",
        "raw_locator": {"file": "bukhari_001.json", "row_no": 7},
    })]
    assert build_evidences(hits)[0].raw_locator["row_no"] == 7
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_evidence.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.evidence'`.

- [ ] **Step 3: Implement `app/rag/evidence.py`**

```python
from dataclasses import dataclass, field

from app.retrieval.base import RetrievalHit


@dataclass
class Evidence:
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str
    score: float
    raw_locator: dict = field(default_factory=dict)


def build_evidences(hits: list[RetrievalHit], *, limit: int = 10) -> list[Evidence]:
    out: list[Evidence] = []
    for hit in hits[:limit]:
        payload = hit.payload or {}
        out.append(Evidence(
            evidence_id=f"EV-{len(out) + 1:03d}",
            source_id=payload.get("source_id", hit.source_id),
            source_type=payload.get("source_type", ""),
            source_name=payload.get("source_name", ""),
            reference=payload.get("reference", ""),
            arabic=payload.get("arabic", ""),
            indonesian=payload.get("indonesian") or payload.get("english") or "",
            score=hit.score,
            raw_locator=dict(payload.get("raw_locator") or {}),
        ))
    return out
```

- [ ] **Step 4: Run evidence tests to verify they pass**

Run: `uv run pytest tests/test_evidence.py -v`
Expected: PASS.

- [ ] **Step 5: Add pipeline integration test**

In `tests/test_context_pipeline.py`, update `_hit` to carry a representative payload and add:

```python
def test_turn_result_carries_evidences(tmp_path):
    first = "Bagaimana hukum air sedikit terkena najis?"
    retriever = FakeRetriever({first: [_hit("bukhari:book-4:row-105")]})
    result = _pipe(tmp_path, retriever).ask("c1", first)
    assert len(result.evidences) == 1
    e = result.evidences[0]
    assert e.evidence_id == "EV-001"
    assert e.source_id == "bukhari:book-4:row-105"
```

And change the local `_hit` factory to:

```python
def _hit(source_id, origin="dense"):
    return RetrievalHit(
        source_id=source_id, score=0.9, rank=0, origin=origin,
        payload={
            "source_id": source_id, "source_type": "hadith",
            "source_name": "Shahih Bukhari", "reference": "HR Bukhari 1",
            "arabic": "نِيَّةُ", "indonesian": "Niat",
            "raw_locator": {"file": "bukhari_001.json", "row_no": 1},
        },
    )
```

- [ ] **Step 6: Run pipeline tests to verify the new assertion fails**

Run: `uv run pytest tests/test_context_pipeline.py -v`
Expected: FAIL with `AttributeError: 'TurnResult' object has no attribute 'evidences'`.

- [ ] **Step 7: Wire `evidences` into `TurnResult`**

In `app/context/pipeline.py`, add import `from app.rag.evidence import Evidence, build_evidences`; add field to `TurnResult`:

```python
    evidences: list[Evidence] = field(default_factory=list)
```

In `ask`, build after `evidence_ids`:

```python
        evidences = build_evidences(hits, limit=MAX_EVIDENCE_IDS)
```

and pass `evidences=list(evidences)` in the `TurnResult` constructor.

- [ ] **Step 8: Run pipeline + evidence tests**

Run: `uv run pytest tests/test_context_pipeline.py tests/test_evidence.py -q`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add app/rag/evidence.py app/context/pipeline.py tests/test_evidence.py tests/test_context_pipeline.py
git commit -m "feat(w6): Evidence Object with raw_locator built in ConversationPipeline"
```

---

### Task 3: Cross-encoder reranker + wrapper (Task 6.3)

**Files:**
- Create: `app/retrieval/reranker.py`
- Create: `app/retrieval/reranked.py`
- Test: `tests/test_reranker.py`, `tests/test_reranked.py`

**Interfaces:**
- Consumes: `RetrievalHit` payload (`indonesian`, `english`, `arabic` keys); any retriever exposing `search(query, *, lang=None, top_k=...)`.
- Produces: `Reranker` protocol (`is_ready() -> bool`, `rerank(query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]`), `CrossEncoderReranker(model_name="BAAI/bge-reranker-base", *, device=None)`, `rerank_text(hit) -> str`, `RerankedRetriever(base, reranker=None, *, candidate_k=50)`. Task 4's eval CLI imports `CrossEncoderReranker` and `RerankedRetriever`.

- [ ] **Step 1: Write the failing reranker tests**

Create `tests/test_reranker.py`:

```python
import pytest

from app.retrieval.base import RetrievalHit
from app.retrieval.reranker import CrossEncoderReranker, Reranker, rerank_text


def _hit(source_id, payload):
    return RetrievalHit(source_id=source_id, score=0.5, rank=0, origin="dense", payload=payload)


def test_rerank_text_prefers_indonesian():
    hit = _hit("x:1", {"indonesian": "Wahai orang beriman", "english": "O believers"})
    assert rerank_text(hit) == "Wahai orang beriman"


def test_rerank_text_falls_back_english_then_arabic():
    hit = _hit("x:1", {"english": "O believers", "arabic": "يَا أَيُّهَا"})
    hit2 = _hit("x:2", {"arabic": "يَا أَيُّهَا"})
    assert rerank_text(hit) == "O believers"
    assert rerank_text(hit2) == "يَا أَيُّهَا"


def test_rerank_text_empty_payload_returns_empty():
    assert rerank_text(_hit("x:1", {})) == ""


def test_cross_encoder_reranks_and_reassigns_ranks(monkeypatch):
    class FakeModel:
        def predict(self, pairs):
            return [10.0 if text == "best" else 1.0 for _, text in pairs]

    monkeypatch.setattr(
        "app.retrieval.reranker.CrossEncoder", lambda *a, **kw: FakeModel()
    )
    reranker = CrossEncoderReranker()
    hits = [_hit("a", {"indonesian": "worst"}), _hit("b", {"indonesian": "best"})]
    result = reranker.rerank("query", hits, top_k=2)
    assert [h.source_id for h in result] == ["b", "a"]
    assert [h.rank for h in result] == [1, 2]
    assert result[0].score == 10.0


def test_cross_encoder_truncates_to_top_k(monkeypatch):
    class FakeModel:
        def predict(self, pairs):
            return [float(i) for i in range(len(pairs))]

    monkeypatch.setattr(
        "app.retrieval.reranker.CrossEncoder", lambda *a, **kw: FakeModel()
    )
    hits = [_hit(f"s:{i}", {}) for i in range(5)]
    result = CrossEncoderReranker().rerank("query", hits, top_k=2)
    assert len(result) == 2 and result[0].rank == 1


def test_cross_encoder_empty_hits_returns_empty_without_loading(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "app.retrieval.reranker.CrossEncoder",
        lambda *a, **kw: calls.append(1) or (_ for _ in ()).throw(AssertionError("loaded")),
    )
    assert CrossEncoderReranker().rerank("query", [], top_k=5) == []
    assert calls == []


def test_cross_encoder_top_k_zero_returns_empty(monkeypatch):
    class FakeModel:
        def predict(self, pairs):
            return []

    monkeypatch.setattr(
        "app.retrieval.reranker.CrossEncoder", lambda *a, **kw: FakeModel()
    )
    assert CrossEncoderReranker().rerank("query", [_hit("a", {})], top_k=0) == []


def test_lazy_load_not_ready_before_first_rerank(monkeypatch):
    monkeypatch.setattr("app.retrieval.reranker.CrossEncoder", lambda *a, **kw: None)
    reranker = CrossEncoderReranker()
    assert not reranker.is_ready()
    reranker.rerank("q", [], top_k=5)
    assert not reranker.is_ready()  # empty rerank must not load the model


def test_is_ready_true_after_real_rerank(monkeypatch):
    class FakeModel:
        def predict(self, pairs):
            return [1.0 for _ in pairs]

    monkeypatch.setattr(
        "app.retrieval.reranker.CrossEncoder", lambda *a, **kw: FakeModel()
    )
    reranker = CrossEncoderReranker()
    reranker.rerank("q", [_hit("a", {})], top_k=1)
    assert reranker.is_ready()


def test_protocol_duck_typing():
    class FakeReranker:
        def is_ready(self):
            return True

        def rerank(self, query, hits, *, top_k):
            return []

    assert isinstance(FakeReranker(), Reranker)  # runtime_checkable protocol
```

Note: `Reranker` must be declared with `@runtime_checkable` for the last test — see implementation.

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_reranker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.retrieval.reranker'`.

- [ ] **Step 3: Implement `app/retrieval/reranker.py`**

```python
from typing import Optional, Protocol, runtime_checkable

from app.retrieval.base import RetrievalHit


@runtime_checkable
class Reranker(Protocol):
    def is_ready(self) -> bool: ...
    def rerank(self, query: str, hits: list[RetrievalHit], *,
               top_k: int) -> list[RetrievalHit]: ...


def rerank_text(hit: RetrievalHit) -> str:
    payload = hit.payload or {}
    return payload.get("indonesian") or payload.get("english") or payload.get("arabic") or ""


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-base", *,
                 device: Optional[str] = None):
        self._model_name = model_name
        self._device = device
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def _load(self) -> None:
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(self._model_name, device=self._device)

    def rerank(self, query: str, hits: list[RetrievalHit], *,
               top_k: int) -> list[RetrievalHit]:
        if not hits or top_k <= 0:
            return []
        if self._model is None:
            self._load()
        pairs = [(query, rerank_text(hit)) for hit in hits]
        scores = self._model.predict(pairs)
        ordered = sorted(zip(hits, scores), key=lambda pair: pair[1], reverse=True)
        out: list[RetrievalHit] = []
        for hit, score in ordered:
            if len(out) >= top_k:
                break
            out.append(RetrievalHit(
                source_id=hit.source_id, score=float(score), rank=len(out) + 1,
                origin=hit.origin, payload=dict(hit.payload),
            ))
        return out
```

Notes: lazy import keeps fast tests network-free; empty/zero-top_k guard runs before load; stable sort preserves input order on ties.

- [ ] **Step 4: Run reranker tests to verify they pass**

Run: `uv run pytest tests/test_reranker.py -v`
Expected: PASS.

- [ ] **Step 5: Write the failing wrapper tests**

Create `tests/test_reranked.py`:

```python
from app.retrieval.base import RetrievalHit
from app.retrieval.reranked import RerankedRetriever


def _hit(source_id, score=0.5):
    return RetrievalHit(source_id=source_id, score=score, rank=0, origin="dense", payload={})


class FakeBase:
    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, query, *, lang=None, top_k=10):
        self.calls.append({"query": query, "lang": lang, "top_k": top_k})
        return list(self.hits)[:top_k]


class FakeReranker:
    def __init__(self):
        self.calls = []

    def is_ready(self):
        return True

    def rerank(self, query, hits, *, top_k):
        self.calls.append({"query": query, "n": len(hits), "top_k": top_k})
        return list(reversed(hits))[:top_k]


def test_reranked_fetches_candidate_k_and_reranks_to_top_k():
    base = FakeBase([_hit(f"s:{i}") for i in range(10)])
    reranker = FakeReranker()
    ret = RerankedRetriever(base, reranker, candidate_k=50)
    result = ret.search("query", top_k=5)
    assert base.calls[0]["top_k"] == 50
    assert reranker.calls == [{"query": "query", "n": 10, "top_k": 5}]
    assert [h.source_id for h in result] == [f"s:{i}" for i in range(9, 4, -1)]
    assert [h.rank for h in result] == [1, 2, 3, 4, 5]


def test_reranked_without_reranker_is_passthrough_slice():
    base = FakeBase([_hit(f"s:{i}") for i in range(10)])
    ret = RerankedRetriever(base, None, candidate_k=50)
    result = ret.search("query", top_k=3)
    assert [h.source_id for h in result] == ["s:0", "s:1", "s:2"]


def test_reranked_forwards_lang():
    base = FakeBase([])
    RerankedRetriever(base, FakeReranker()).search("query", lang="id", top_k=5)
    assert base.calls[0]["lang"] == "id"
```

- [ ] **Step 6: Run wrapper tests to verify they fail**

Run: `uv run pytest tests/test_reranked.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.retrieval.reranked'`.

- [ ] **Step 7: Implement `app/retrieval/reranked.py`**

```python
from typing import Optional

from app.retrieval.base import RetrievalHit


class RerankedRetriever:
    def __init__(self, base, reranker=None, *, candidate_k: int = 50):
        self._base = base
        self._reranker = reranker
        self._candidate_k = candidate_k

    def search(self, query: str, *, lang: Optional[str] = None,
               top_k: int = 10) -> list[RetrievalHit]:
        candidates = self._base.search(query, lang=lang, top_k=self._candidate_k)
        if self._reranker is None:
            return candidates[:top_k]
        return self._reranker.rerank(query, candidates, top_k=top_k)
```

- [ ] **Step 8: Run all Task 3 tests**

Run: `uv run pytest tests/test_reranker.py tests/test_reranked.py -q`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add app/retrieval/reranker.py app/retrieval/reranked.py tests/test_reranker.py tests/test_reranked.py
git commit -m "feat(w6): opt-in cross-encoder reranker and RerankedRetriever wrapper"
```

---

### Task 4: Eval CLI fusion + rerank flags

**Files:**
- Modify: `scripts/evaluate_retrieval.py`
- Test: `tests/test_evaluate_cli.py`

**Interfaces:**
- Consumes: `BalancedRetriever(fusion=...)` (Task 1), `RerankedRetriever` + `CrossEncoderReranker` (Task 3), existing `build_retriever` / `run_retrieval_eval` / `main`.
- Produces: `--fusion rrf|interleave`, `--rerank [MODEL]` flags; `compose_slug(..., fusion=None, rerank=False)`; defaults `DEFAULT_OUT_DIR="evaluation/results/v2/week6"`, `--tag` default `"w6"`.

- [ ] **Step 1: Write the failing CLI tests**

In `tests/test_evaluate_cli.py`, add:

```python
def test_compose_slug_fusion_and_rerank():
    from scripts.evaluate_retrieval import compose_slug

    assert compose_slug("dense+sparse", "golden", "none", "none", fusion="rrf") == \
        "dense-sparse-rrf"
    assert compose_slug("dense+sparse", "golden", "none", "none",
                        fusion="rrf", rerank=True) == "dense-sparse-rrf-rerank"
    assert compose_slug("dense+sparse", "golden", "none", "none",
                        fusion="interleave") == "dense-sparse-interleave"
    # no fusion/rerank -> unchanged legacy slugs
    assert compose_slug("dense", "golden", "none", "none") == "dense"
    assert compose_slug("dense+sparse", "golden", "none", "none") == "dense-sparse"


def test_main_rejects_fusion_without_sparse_mode():
    with pytest.raises(SystemExit):
        main(["--fusion", "rrf", "--mode", "dense"])


def test_main_rejects_rerank_without_sparse_mode():
    with pytest.raises(SystemExit):
        main(["--rerank", "--mode", "dense"])


def test_main_rejects_unknown_fusion():
    with pytest.raises(SystemExit):
        main(["--fusion", "bogus"])
```

Also assert `main(["--help"])` (already covered) still exits 0.

- [ ] **Step 2: Run CLI tests to verify they fail**

Run: `uv run pytest tests/test_evaluate_cli.py -v -k "fusion or rerank"`
Expected: FAIL — `compose_slug() got an unexpected keyword argument 'fusion'`; `--fusion` unrecognized argument.

- [ ] **Step 3: Implement CLI changes in `scripts/evaluate_retrieval.py`**

a) Imports: add

```python
from app.retrieval.reranked import RerankedRetriever
from app.retrieval.reranker import CrossEncoderReranker
```

b) Constants: `DEFAULT_OUT_DIR = "evaluation/results/v2/week6"`; `FUSIONS = ("rrf", "interleave")`.

c) `compose_slug` gains trailing params and appends parts:

```python
def compose_slug(mode, lang_source, expansion, ar_translate, norm_ar="off",
                 dense_model="e5-base", fusion=None, rerank=False):
    # ... existing parts ...
    if fusion is not None:
        parts.append(fusion)
    if rerank:
        parts.append("rerank")
    return "-".join(parts)
```

d) `build_retriever` gains `fusion: str | None = None` param, passes `fusion=fusion` to `BalancedRetriever`.

e) `main` parser additions:

```python
    parser.add_argument("--fusion", choices=FUSIONS, default=None,
                        help="merge mode when both dense+sparse paths run: rrf "
                             "(default when both paths are active) or interleave (legacy)")
    parser.add_argument(
        "--rerank", nargs="?", const="BAAI/bge-reranker-base", default=None,
        help="opt-in cross-encoder reranker over fetched candidates (slow: downloads the model)",
    )
    parser.add_argument("--tag", default="w6")
```

Validation (alongside the existing expansion check):

```python
    if args.fusion and "sparse" not in args.mode:
        parser.error("--fusion requires --mode to include sparse")
    if args.rerank and "sparse" not in args.mode:
        parser.error("--rerank requires --mode to include sparse (rerank over fused candidates)")
```

f) After `run_retrieval_eval` builds its retriever... simplest: pass through `run_retrieval_eval(client, ..., fusion=args.fusion)` and wrap there:

```python
    retriever = build_retriever(..., fusion=fusion)
    if rerank:
        retriever = RerankedRetriever(retriever, CrossEncoderReranker(rerank), candidate_k=50)
```

So `run_retrieval_eval` signature gains `fusion: str | None = None, rerank: str | None = None`; `main` passes `fusion=args.fusion, rerank=args.rerank`.

g) `slug` computation in `main`:

```python
    slug = compose_slug(args.mode, args.lang_source, args.expansion, args.ar_translate,
                        args.norm_ar, args.dense_model, fusion=args.fusion,
                        rerank=args.rerank is not None)
```

Print `fusion=` and `rerank=` in the summary line when set.

- [ ] **Step 4: Run CLI tests**

Run: `uv run pytest tests/test_evaluate_cli.py -v`
Expected: PASS (all).

- [ ] **Step 5: Verify flags parse without a live Qdrant (help path)**

Run: `uv run python scripts/evaluate_retrieval.py --help`
Expected: usage shows `--fusion`, `--rerank`, no crash.

- [ ] **Step 6: Commit**

```bash
git add scripts/evaluate_retrieval.py tests/test_evaluate_cli.py
git commit -m "feat(w6): eval CLI --fusion and --rerank flags for the 4-way matrix"
```

---

### Task 5: 4-way eval matrix run (slow, needs live Qdrant)

**Files:**
- Create: `evaluation/results/v2/week6/*.csv` (committed artifacts)

**Interfaces:**
- Consumes: Task 4 CLI; Qdrant at `http://localhost:6333` with collection `islamic-sources-v3-kitab`.

- [ ] **Step 1: Start/verify Qdrant and run mode A (dense baseline)**

Run:
```bash
uv run python scripts/evaluate_retrieval.py --collection islamic-sources-v3-kitab --mode dense --tag w6
```
Expected: exit 0; `evaluation/results/v2/week6/<date>-w6-dense-*.csv` written.

- [ ] **Step 2: Mode B (sparse)**

Run:
```bash
uv run python scripts/evaluate_retrieval.py --collection islamic-sources-v3-kitab --mode sparse --tag w6
```
Expected: exit 0; slug `sparse-*.csv`.

- [ ] **Step 3: Mode C (RRF)**

Run:
```bash
uv run python scripts/evaluate_retrieval.py --collection islamic-sources-v3-kitab --mode dense+sparse --fusion rrf --tag w6
```
Expected: exit 0; slug `dense-sparse-rrf-*.csv`.

- [ ] **Step 4: Mode D (RRF + rerank)**

Run (first run downloads `BAAI/bge-reranker-base`):
```bash
uv run python scripts/evaluate_retrieval.py --collection islamic-sources-v3-kitab --mode dense+sparse --fusion rrf --rerank --tag w6
```
Expected: exit 0; slug `dense-sparse-rrf-rerank-*.csv`.

- [ ] **Step 5: Read the guardrail verdict**

Compare `ndcg@10` (golden `id`/`en`/`ar` rows) across A–D. Record: does C or D beat A? does D beat A? If D > A on nDCG@10 → rerank adoptable (but pipeline wiring stays out of scope unless user approves). If C/D ≤ A → dense stays default, Task 6.4 fusion tuning skipped with documented reason.

- [ ] **Step 6: Commit artifacts**

```bash
git add evaluation/results/v2/week6/
git commit -m "test(w6): 4-way retrieval matrix artifacts (dense/sparse/rrf/rrf+rerank)"
```

---

### Task 6: W6 report + milestone sync

**Files:**
- Create: `docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md`
- Modify: `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md` (W6 checkboxes)

**Interfaces:**
- Consumes: Task 5 CSVs and verdict.

- [ ] **Step 1: Write the W6 report**

`docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md` must contain: the A–D nDCG@10 / recall@10 / MRR table (from the summary CSVs), per-language breakdown, guardrail verdict (dense default kept or lost), Task 6.4 decision (fusion tuning attempted or skipped + reason), Evidence Object confirmation (every evidence carries non-empty `raw_locator.file` — spot-check via a quick REPL assertion against 3 sample hits), carry-over findings (F2 near-dup status on v2 corpus, Arabic rows), and next-week pointer (W7 answer & verification).

- [ ] **Step 2: Update the milestone plan**

In `docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md`, tick Tasks 6.1–6.4 (`- [x]`) and append a decision note line under `## Week 6` recording the guardrail outcome (same style as the W4 notes).

- [ ] **Step 3: Full fast suite before commit**

Run: `uv run pytest -m "not slow" -q`
Expected: PASS, no failures.

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/reports/2026-09-14-v2-week6-reranking-evidence-report.md docs/superpowers/plans/2026-08-27-v2-rebuild-8-weeks.md
git commit -m "docs(w6): Week 6 reranking & evidence report"
```

---

## Self-Review Notes

- Spec coverage: 6.1 → Task 1; 6.2 → Task 2; 6.3 → Task 3; eval flags → Task 4; 4-way matrix + guardrail → Task 5; report/milestone → Task 6. 6.4 conditional path documented in Task 5 Step 5 / Task 6 report.
- No placeholders; all test code and signatures concrete.
- Type consistency: `Evidence`/`build_evidences` names match between Tasks 2, 6; `fusion`/`rrf_k` kwargs consistent between Tasks 1 and 4; `_rrf_fuse` referenced only in Task 1.
