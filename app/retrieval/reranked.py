from app.retrieval.retriever import RetrievalHit


class RerankedRetriever:
    def __init__(self, base, reranker=None, *, candidate_k: int = 50):
        self.base = base
        self.reranker = reranker
        self.candidate_k = candidate_k

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        candidates = self.base.search(query, top_k=self.candidate_k)
        if not candidates:
            return []
        if self.reranker is None:
            return candidates[:top_k]
        return self.reranker.rerank(query, candidates, top_k=top_k)
