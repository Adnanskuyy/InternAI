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
