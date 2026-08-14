from qdrant_client import models

from app.indexing.embedding import query_prefix
from app.retrieval.exact import ExactMatch
from app.retrieval.retriever import RetrievalHit, hit_from_payload

QURAN_FILTER = models.Filter(
    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="quran"))]
)
BUKHARI_FILTER = models.Filter(
    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="hadith"))]
)


class HybridRetriever:
    def __init__(self, client, *, collection, embedder, spec, sparse_encoder, detector=None, expander=None):
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.spec = spec
        self.sparse_encoder = sparse_encoder
        self.detector = detector
        self.expander = expander

    def search(self, query: str, *, top_k: int = 10) -> list[RetrievalHit]:
        exact_hits = self._exact_hits(query) if self.detector is not None else []
        dense_vec = self.embedder.encode([query_prefix(query)])[0]
        sparse_text = self.expander.expand(query) if self.expander else query
        sparse_vec = self.sparse_encoder.encode_queries([sparse_text])[0]
        response = self.client.query_points(
            collection_name=self.collection,
            prefetch=[
                models.Prefetch(query=dense_vec, using="dense", limit=15, filter=QURAN_FILTER),
                models.Prefetch(query=dense_vec, using="dense", limit=20, filter=BUKHARI_FILTER),
                models.Prefetch(query=sparse_vec, using="sparse", limit=15, filter=QURAN_FILTER),
                models.Prefetch(query=sparse_vec, using="sparse", limit=20, filter=BUKHARI_FILTER),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        hits: list[RetrievalHit] = []
        seen: set[str] = set()
        for h in exact_hits:
            seen.add(h.source_id)
            hits.append(h)
        for rank, point in enumerate(response.points, start=1):
            payload = point.payload
            if payload["source_id"] in seen:
                continue
            seen.add(payload["source_id"])
            hits.append(hit_from_payload(payload, rank=rank, score=float(point.score)))
        return hits[:top_k]

    def _exact_hits(self, query: str) -> list[RetrievalHit]:
        hits: list[RetrievalHit] = []
        for match in self.detector.detect(query):
            for point in self._lookup(match):
                hits.append(hit_from_payload(point.payload, rank=0, score=1.0))
        seen: set[str] = set()
        unique: list[RetrievalHit] = []
        for h in hits:
            if h.source_id not in seen:
                seen.add(h.source_id)
                unique.append(h)
        return unique

    def _lookup(self, match: ExactMatch):
        if match.kind == "quran":
            points = self._scroll_payloads(
                models.Filter(
                    must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=match.source_id))]
                ),
                limit=10,
            )
            points.sort(key=lambda p: p.payload.get("source_key") != "quran_id")
            return points
        number = match.reference_number
        points = self._scroll_payloads(
            models.Filter(
                must=[models.FieldCondition(key="metadata.primary_reference", match=models.MatchAny(any=[str(number)]))]
            ),
            limit=50,
        )
        return [
            p
            for p in points
            if str(number) in str(p.payload.get("metadata", {}).get("raw_reference", ""))
        ]

    def _scroll_payloads(self, payload_filter, limit: int):
        page, _ = self.client.scroll(
            collection_name=self.collection,
            limit=limit,
            with_payload=True,
            scroll_filter=payload_filter,
        )
        return page
