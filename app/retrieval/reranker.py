from dataclasses import replace
from typing import Protocol

from app.retrieval.retriever import RetrievalHit


def rerank_text(hit: RetrievalHit) -> str:
    return hit.indonesian or hit.english or hit.arabic


class Reranker(Protocol):
    def is_ready(self) -> bool: ...

    def rerank(self, query: str, hits: list[RetrievalHit], *, top_k: int) -> list[RetrievalHit]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-base", *, device: str | None = None):
        self.model_name = model_name
        self.device = device
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def rerank(self, query, hits, *, top_k):
        self._model = self._load()
        if not hits or top_k <= 0:
            return []
        pairs = [(query, rerank_text(hit)) for hit in hits]
        scores = self._model.predict(pairs)
        ordered = sorted(zip(scores, hits), key=lambda pair: pair[0], reverse=True)
        return [
            replace(hit, rank=rank, score=float(score))
            for rank, (score, hit) in enumerate(ordered[:top_k], start=1)
        ]

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name, device=self.device)
        return self._model
