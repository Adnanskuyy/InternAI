from typing import Protocol

from qdrant_client.models import SparseVector


class SparseEncoder(Protocol):
    def encode_documents(self, texts: list[str], *, batch_size: int = 64) -> list[SparseVector]: ...
    def encode_queries(self, texts: list[str]) -> list[SparseVector]: ...


class BM25Tokenizer:
    def __init__(self, model_name: str = "Qdrant/bm25"):
        self.model_name = model_name
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def _load(self):
        if self._model is None:
            from fastembed import SparseTextEmbedding

            self._model = SparseTextEmbedding(model_name=self.model_name)
        return self._model

    def encode_documents(self, texts: list[str], *, batch_size: int = 64) -> list[SparseVector]:
        embeddings = self._load().embed(list(texts), batch_size=batch_size)
        return [self._to_sparse_vector(e) for e in embeddings]

    def encode_queries(self, texts: list[str]) -> list[SparseVector]:
        embeddings = self._load().query_embed(list(texts))
        return [self._to_sparse_vector(e) for e in embeddings]

    @staticmethod
    def _to_sparse_vector(embedding) -> SparseVector:
        indices = embedding.indices.tolist() if hasattr(embedding.indices, "tolist") else list(embedding.indices)
        values = embedding.values.tolist() if hasattr(embedding.values, "tolist") else list(embedding.values)
        return SparseVector(indices=[int(i) for i in indices], values=[float(v) for v in values])
