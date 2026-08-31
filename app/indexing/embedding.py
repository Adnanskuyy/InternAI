from typing import Protocol

from qdrant_client.models import SparseVector

DENSE_MODEL = "intfloat/multilingual-e5-base"
SPARSE_MODEL = "Qdrant/bm25"


class DenseEncoder(Protocol):
    model_name: str
    dim: int
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class SparseEncoder(Protocol):
    model_name: str
    def encode(self, texts: list[str]) -> list[SparseVector]: ...


class FastembedDense:
    model_name = DENSE_MODEL
    dim = 768

    def __init__(self, model_name: str = DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from fastembed import TextEmbedding
            self._model = TextEmbedding(model_name=self.model_name)
        return [list(vec) for vec in self._model.embed(texts)]


class FastembedBM25:
    model_name = SPARSE_MODEL

    def __init__(self, model_name: str = SPARSE_MODEL):
        self.model_name = model_name
        self._model = None

    def encode(self, texts: list[str]) -> list[SparseVector]:
        if self._model is None:
            from fastembed import SparseTextEmbedding
            self._model = SparseTextEmbedding(model_name=self.model_name)
        return [
            SparseVector(indices=list(e.indices), values=list(e.values))
            for e in self._model.embed(texts)
        ]
