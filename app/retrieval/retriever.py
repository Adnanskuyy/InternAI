from dataclasses import dataclass

from app.retrieval.models import ModelSpec


@dataclass
class RetrievalHit:
    rank: int
    score: float
    source_key: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None
    english: str | None
    metadata: dict
    raw_locator: dict


class Retriever:
    def __init__(self, client, *, collection: str, embedder, spec: ModelSpec):
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.spec = spec

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        text = query
        if self.spec.query_prefix:
            text = f"{self.spec.query_prefix}{text}"
        vector = self.embedder.encode([text])[0]
        response = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            limit=top_k,
            with_payload=True,
        )
        hits = []
        for rank, point in enumerate(response.points, start=1):
            payload = point.payload
            hits.append(
                RetrievalHit(
                    rank=rank,
                    score=float(point.score),
                    source_key=payload["source_key"],
                    source_id=payload["source_id"],
                    source_type=payload["source_type"],
                    source_name=payload["source_name"],
                    reference=payload["reference"],
                    arabic=payload["arabic"],
                    indonesian=payload.get("indonesian"),
                    english=payload.get("english"),
                    metadata=payload["metadata"],
                    raw_locator=payload["raw_locator"],
                )
            )
        return hits
