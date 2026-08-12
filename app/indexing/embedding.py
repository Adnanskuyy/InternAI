from hashlib import sha256
from typing import Protocol


def passage_prefix(text: str) -> str:
    return f"passage: {text}"


def query_prefix(text: str) -> str:
    return f"query: {text}"


class Embedder(Protocol):
    def is_ready(self) -> bool: ...

    def encode(self, texts: list[str], *, batch_size: int = 32) -> list[list[float]]: ...


class MultilingualE5Embedder:
    def __init__(self, model_name: str = "intfloat/multilingual-e5-base"):
        self.model_name = model_name
        self._model = None

    def is_ready(self) -> bool:
        return self._model is not None

    def encode(self, texts, *, batch_size=32):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        vectors = self._model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True
        )
        return [v.tolist() for v in vectors]


class FakeEmbedder:
    def __init__(self, dim: int = 768):
        self.dim = dim

    def is_ready(self) -> bool:
        return True

    def encode(self, texts, *, batch_size=32):
        vectors = []
        for text in texts:
            digest = sha256(text.encode("utf-8")).digest()
            vectors.append([(digest[i % len(digest)] / 255.0) for i in range(self.dim)])
        return vectors
