from typing import Protocol

from qdrant_client.models import SparseVector

DENSE_MODEL = "intfloat/multilingual-e5-base"
SPARSE_MODEL = "Qdrant/bm25"


class DenseEncoder(Protocol):
    model_name: str
    dim: int
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def embed_queries(self, texts: list[str]) -> list[list[float]]: ...


class SparseEncoder(Protocol):
    model_name: str
    def encode(self, texts: list[str]) -> list[SparseVector]: ...


class STDense:
    model_name = DENSE_MODEL
    dim = 768
    PASSAGE_PREFIX = "passage: "
    QUERY_PREFIX = "query: "

    def __init__(self, model_name: str = DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def _encode(self, prefixed: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        encoded = self._model.encode(
            prefixed, normalize_embeddings=True, show_progress_bar=False,
        )
        return [list(map(float, vec)) for vec in encoded]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.PASSAGE_PREFIX + t for t in texts])

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._encode([self.QUERY_PREFIX + t for t in texts])


BGE_DENSE_MODEL = "BAAI/bge-m3"


class BGE3Dense:
    model_name = BGE_DENSE_MODEL
    dim = 1024
    # bge-m3 (FlagEmbedding BGE-M3) uses NO input prefixes, unlike e5.

    def __init__(self, model_name: str = BGE_DENSE_MODEL):
        self.model_name = model_name
        self._model = None

    def _encode(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        encoded = self._model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False,
        )
        return [list(map(float, vec)) for vec in encoded]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return self._encode(list(texts))

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._encode(list(texts))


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
