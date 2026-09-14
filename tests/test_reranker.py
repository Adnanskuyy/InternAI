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
