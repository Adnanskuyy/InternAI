from dataclasses import replace

from app.retrieval.reranker import CrossEncoderReranker, Reranker, rerank_text
from app.retrieval.retriever import RetrievalHit


def _hit(source_id: str, *, indonesian: str | None = None, english: str | None = None, arabic: str | None = None) -> RetrievalHit:
    return RetrievalHit(
        rank=1, score=0.1, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="ref",
        arabic=arabic or "", indonesian=indonesian, english=english,
        metadata={}, raw_locator={},
    )


def test_rerank_text_prefers_indonesian():
    hit = _hit("quran:5:6", indonesian="Wahai orang beriman", english="O believers", arabic="يَا أَيُّهَا")
    assert rerank_text(hit) == "Wahai orang beriman"


def test_rerank_text_falls_back_english_then_arabic():
    hit = _hit("quran:5:6", english="O believers", arabic="يَا أَيُّهَا")
    assert rerank_text(hit) == "O believers"
    hit2 = _hit("quran:5:6", arabic="يَا أَيُّهَا")
    assert rerank_text(hit2) == "يَا أَيُّهَا"


class _DeterministicCrossEncoder:
    def __init__(self, scores_by_text: dict[str, float]):
        self.scores_by_text = scores_by_text

    def predict(self, pairs):
        return [self.scores_by_text[pair[1]] for pair in pairs]


class _FakeModelLoader:
    def __init__(self, model):
        self.model = model
        self.loads = 0

    def __call__(self):
        self.loads += 1
        return self.model


def test_cross_encoder_reranks_and_reassigns_ranks(monkeypatch):
    hits = [_hit("a", indonesian="first"), _hit("b", indonesian="second"), _hit("c", indonesian="third")]
    fake = _FakeModelLoader(_DeterministicCrossEncoder({"first": 0.2, "second": 0.9, "third": 0.5}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    reranker = CrossEncoderReranker()
    result = reranker.rerank("query", hits, top_k=3)
    assert [h.source_id for h in result] == ["b", "c", "a"]
    assert [h.rank for h in result] == [1, 2, 3]
    assert [h.score for h in result] == [0.9, 0.5, 0.2]
    assert fake.loads == 1


def test_cross_encoder_truncates_to_top_k(monkeypatch):
    hits = [_hit("a", indonesian="first"), _hit("b", indonesian="second")]
    fake = _FakeModelLoader(_DeterministicCrossEncoder({"first": 0.2, "second": 0.9}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    result = CrossEncoderReranker().rerank("query", hits, top_k=1)
    assert [h.source_id for h in result] == ["b"]
    assert result[0].rank == 1


def test_cross_encoder_empty_hits(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    assert CrossEncoderReranker().rerank("query", [], top_k=5) == []


def test_cross_encoder_zero_top_k(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    hits = [_hit("a", indonesian="first")]
    assert CrossEncoderReranker().rerank("query", hits, top_k=0) == []


def test_is_ready_before_and_after_load(monkeypatch):
    fake = _FakeModelLoader(_DeterministicCrossEncoder({"first": 0.5}))
    monkeypatch.setattr(CrossEncoderReranker, "_load", fake)
    reranker = CrossEncoderReranker()
    assert not reranker.is_ready()
    reranker.rerank("q", [_hit("a", indonesian="first")], top_k=5)
    assert reranker.is_ready()
