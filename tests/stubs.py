import hashlib
import math

from qdrant_client.models import SparseVector


class StubDense:
    model_name = "stub-dense"
    dim = 8
    QUERY_PREFIX = "query: "

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            seed = hashlib.sha256(text.encode("utf-8")).digest()
            vec = [((seed[i % len(seed)] / 255.0) - 0.5) for i in range(self.dim)]
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self.embed([self.QUERY_PREFIX + t for t in texts])


class StubSparse:
    model_name = "stub-sparse"

    def encode(self, texts: list[str]) -> list[SparseVector]:
        out = []
        for text in texts:
            tokens = text.lower().split()
            indices = sorted({int.from_bytes(hashlib.sha256(t.encode()).digest()[:4], "big") for t in tokens})
            out.append(SparseVector(indices=indices, values=[1.0] * len(indices)))
        return out
