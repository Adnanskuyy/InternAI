from typing import Optional, Protocol, runtime_checkable

from app.retrieval.base import RetrievalHit

CrossEncoder = None  # set lazily in _load(); tests monkeypatch this attribute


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
        global CrossEncoder
        if CrossEncoder is None:
            from sentence_transformers import CrossEncoder as _CE

            CrossEncoder = _CE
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
