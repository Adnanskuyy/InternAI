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
        reranked = self._reranker.rerank(query, candidates, top_k=top_k)
        return [RetrievalHit(
            source_id=h.source_id, score=h.score, rank=i + 1,
            origin=h.origin, payload=h.payload,
        ) for i, h in enumerate(reranked)]
