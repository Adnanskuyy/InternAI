from dataclasses import dataclass

from qdrant_client import models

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


def hit_from_payload(payload: dict, *, rank: int, score: float) -> RetrievalHit:
    return RetrievalHit(
        rank=rank,
        score=score,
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


def fetch_by_source_id(client, *, collection: str, source_id: str) -> RetrievalHit | None:
    page, _ = client.scroll(
        collection_name=collection,
        limit=10,
        with_payload=True,
        scroll_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="source_id", match=models.MatchValue(value=source_id)
                )
            ]
        ),
    )
    if not page:
        return None
    page.sort(key=lambda p: p.payload.get("source_key") != "quran_id")
    return hit_from_payload(page[0].payload, rank=0, score=1.0)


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
            using="dense",
            limit=top_k,
            with_payload=True,
        )
        return [
            hit_from_payload(point.payload, rank=rank, score=float(point.score))
            for rank, point in enumerate(response.points, start=1)
        ]
