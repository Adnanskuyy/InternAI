from collections.abc import Callable
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.indexing.indexer import point_id
from app.retrieval.base import HADITH_POOL, KITAB_POOL, QURAN_POOL, ROUTABLE_LANGS, RetrievalHit
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector
from app.retrieval.language import detect_language
from app.retrieval.sparse import BM25Retriever

QURAN_TYPE = "quran"
HADITH_TYPE = "hadith"
KITAB_TYPE = "kitab"


def _source_filter(source_type: str) -> Filter:
    return Filter(must=[FieldCondition(key="source_type", match=MatchValue(value=source_type))])


def _interleave(a: list[RetrievalHit], b: list[RetrievalHit]) -> list[RetrievalHit]:
    out: list[RetrievalHit] = []
    for i in range(max(len(a), len(b))):
        if i < len(a):
            out.append(a[i])
        if i < len(b):
            out.append(b[i])
    return out


def _rrf_fuse(lists: list[list[RetrievalHit]], k: int) -> list[RetrievalHit]:
    scores: dict[str, float] = {}
    first: dict[str, RetrievalHit] = {}
    for lst in lists:
        for rank, hit in enumerate(lst, start=1):
            scores[hit.source_id] = scores.get(hit.source_id, 0.0) + 1.0 / (k + rank)
            first.setdefault(hit.source_id, hit)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        RetrievalHit(source_id=sid, score=score, rank=0,
                     origin=first[sid].origin, payload=dict(first[sid].payload))
        for sid, score in ordered
    ]


class BalancedRetriever:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        dense: Optional[DenseRetriever] = None,
        sparse: Optional[BM25Retriever] = None,
        exact: Optional[ExactDetector] = None,
        *,
        paths: tuple[str, ...] = ("dense",),
        quran_pool: int = QURAN_POOL,
        hadith_pool: int = HADITH_POOL,
        kitab_pool: int = KITAB_POOL,
        query_transformer: Optional[Callable[[str, str], tuple[str, str]]] = None,
        sparse_query_transformer: Optional[Callable[[str], str]] = None,
        rrf_k: int = 60,
        fusion: Optional[str] = None,
    ):
        if not paths or any(p not in ("dense", "sparse") for p in paths):
            raise ValueError(f"paths must be a non-empty subset of ('dense','sparse'), got {paths!r}")
        if "dense" in paths and dense is None:
            raise ValueError("paths includes 'dense' but no DenseRetriever was provided")
        if "sparse" in paths and sparse is None:
            raise ValueError("paths includes 'sparse' but no BM25Retriever was provided")
        if fusion not in (None, "rrf", "interleave"):
            raise ValueError(f"fusion must be None, 'rrf', or 'interleave', got {fusion!r}")
        if fusion == "rrf" and not ("dense" in paths and "sparse" in paths):
            raise ValueError("fusion='rrf' requires both 'dense' and 'sparse' paths")
        self._client = client
        self._collection = collection
        self._dense = dense
        self._sparse = sparse
        self._exact = exact
        self._paths = tuple(paths)
        self._pools = {QURAN_TYPE: quran_pool, HADITH_TYPE: hadith_pool, KITAB_TYPE: kitab_pool}
        self._transformer = query_transformer
        self._sparse_transformer = sparse_query_transformer
        self._rrf_k = rrf_k
        self._fusion = fusion or ("rrf" if "sparse" in paths and "dense" in paths else None)

    def fetch_by_source_id(self, source_id: str) -> Optional[RetrievalHit]:
        records = self._client.retrieve(
            self._collection, ids=[point_id(source_id)], with_payload=True
        )
        if not records:
            return None
        return RetrievalHit(
            source_id=source_id,
            score=1.0,
            rank=0,
            origin="fetch",
            payload=dict(records[0].payload or {}),
        )

    def search(
        self,
        query: str,
        *,
        lang: Optional[str] = None,
        top_k: int = 10,
    ) -> list[RetrievalHit]:
        lang = lang or detect_language(query)
        if lang not in ROUTABLE_LANGS:
            raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")

        exact_hits: dict[str, RetrievalHit] = {}
        if self._exact is not None:
            for match in self._exact.detect(query):
                hit = self.fetch_by_source_id(match.source_id)
                if hit is None:
                    continue
                exact_hits.setdefault(
                    match.source_id,
                    RetrievalHit(
                        source_id=hit.source_id, score=1.0, rank=0,
                        origin="exact", payload=hit.payload,
                    ),
                )
        hits = list(exact_hits.values())

        text = query
        if self._transformer is not None:
            text, lang = self._transformer(query, lang)
            if lang not in ROUTABLE_LANGS:
                raise ValueError(f"lang must be one of {ROUTABLE_LANGS}, got {lang!r}")
        sparse_text = self._sparse_transformer(text) if self._sparse_transformer is not None else text

        dense_ranked: list[RetrievalHit] = []
        sparse_ranked: list[RetrievalHit] = []
        for stype, pool in self._pools.items():
            pool_filter = _source_filter(stype)
            if "dense" in self._paths:
                dense_ranked.extend(
                    self._dense.search(text, lang=lang, source_filter=pool_filter, limit=pool)
                )
            if "sparse" in self._paths:
                sparse_ranked.extend(
                    self._sparse.search(sparse_text, lang=lang, source_filter=pool_filter, limit=pool)
                )
        dense_ranked.sort(key=lambda h: h.score, reverse=True)
        sparse_ranked.sort(key=lambda h: h.score, reverse=True)

        if self._fusion == "rrf":
            merged = _rrf_fuse([dense_ranked, sparse_ranked], self._rrf_k)
        elif "sparse" in self._paths and "dense" in self._paths:
            merged = _interleave(dense_ranked, sparse_ranked)
        elif "sparse" in self._paths:
            merged = sparse_ranked
        else:
            merged = dense_ranked

        seen = {h.source_id for h in hits}
        final: list[RetrievalHit] = list(hits)  # exact hits first
        for hit in merged:
            if hit.source_id not in seen:
                seen.add(hit.source_id)
                final.append(hit)
        for rank, hit in enumerate(final[:top_k]):
            hit.rank = rank
        return final[:top_k]
