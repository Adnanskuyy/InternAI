from dataclasses import replace

from app.retrieval.reranked import RerankedRetriever
from app.retrieval.retriever import RetrievalHit


def _hit(source_id: str, rank: int) -> RetrievalHit:
    return RetrievalHit(
        rank=rank, score=0.1, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="ref",
        arabic="", indonesian=None, english=None, metadata={}, raw_locator={},
    )


class _Base:
    def __init__(self, hits):
        self.hits = hits
        self.last_top_k = None

    def search(self, query, *, top_k):
        self.last_top_k = top_k
        return self.hits[:top_k]


class _RecordingReranker:
    def __init__(self, order: list[str]):
        self.order = order
        self.last_query = None
        self.last_top_k = None

    def rerank(self, query, hits, *, top_k):
        self.last_query = query
        self.last_top_k = top_k
        by_id = {h.source_id: h for h in hits}
        result = []
        for rank, source_id in enumerate(self.order[:top_k], start=1):
            if source_id in by_id:
                result.append(replace(by_id[source_id], rank=rank, score=0.9))
        return result


def test_reranked_fetches_candidate_k_and_reranks_to_top_k():
    base = _Base([_hit(f"id{i}", i) for i in range(1, 51)])
    reranker = _RecordingReranker([f"id{i}" for i in range(50, 0, -1)])
    retriever = RerankedRetriever(base, reranker, candidate_k=50)
    hits = retriever.search("q", top_k=10)
    assert base.last_top_k == 50
    assert reranker.last_query == "q"
    assert reranker.last_top_k == 10
    assert len(hits) == 10
    assert [h.source_id for h in hits] == [f"id{i}" for i in range(50, 40, -1)]
    assert [h.rank for h in hits] == list(range(1, 11))


def test_reranked_default_candidate_k_is_50():
    base = _Base([_hit("a", 1)])
    retriever = RerankedRetriever(base, _RecordingReranker(["a"]))
    assert retriever.candidate_k == 50
    retriever.search("q", top_k=5)
    assert base.last_top_k == 50


def test_reranked_passthrough_without_reranker():
    base = _Base([_hit("a", 1), _hit("b", 2), _hit("c", 3)])
    retriever = RerankedRetriever(base, reranker=None, candidate_k=50)
    hits = retriever.search("q", top_k=2)
    assert [h.source_id for h in hits] == ["a", "b"]
    assert [h.rank for h in hits] == [1, 2]
    assert base.last_top_k == 50


def test_reranked_empty_base():
    base = _Base([])
    retriever = RerankedRetriever(base, _RecordingReranker([]))
    assert retriever.search("q", top_k=10) == []


def test_reranked_skips_reranker_when_no_candidates():
    base = _Base([])
    reranker = _RecordingReranker([])
    retriever = RerankedRetriever(base, reranker, candidate_k=50)
    hits = retriever.search("q", top_k=10)
    assert hits == []
    assert reranker.last_query is None
    assert reranker.last_top_k is None
