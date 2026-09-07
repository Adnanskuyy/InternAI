from qdrant_client import QdrantClient
from qdrant_client.models import Filter

from app.indexing.arabic_normalizer import light
from app.indexing.embedding import DenseEncoder
from app.retrieval.base import ROUTABLE_LANGS, RetrievalHit


class DenseRetriever:
    def __init__(self, client: QdrantClient, collection: str, dense: DenseEncoder, *, norm_ar: str = "off"):
        if norm_ar not in ("off", "light"):
            raise ValueError(f"norm_ar must be one of ('off', 'light'), got {norm_ar!r}")
        self._client = client
        self._collection = collection
        self._dense = dense
        self._norm_ar = norm_ar

    def search(
        self,
        query: str,
        *,
        lang: str,
        source_filter: Filter | None = None,
        limit: int = 10,
    ) -> list[RetrievalHit]:
        if lang not in ROUTABLE_LANGS:
            raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")
        if self._norm_ar == "light" and lang == "ar":
            query = light(query)
        response = self._client.query_points(
            collection_name=self._collection,
            using=f"dense_{lang}",
            query=self._dense.embed_queries([query])[0],
            limit=limit,
            query_filter=source_filter,
            with_payload=True,
        )
        return [
            RetrievalHit(
                source_id=point.payload["source_id"],
                score=point.score,
                rank=rank,
                origin="dense",
                payload=dict(point.payload),
            )
            for rank, point in enumerate(response.points)
        ]
