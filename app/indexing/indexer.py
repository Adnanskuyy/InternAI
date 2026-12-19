import uuid
from dataclasses import dataclass, field
from typing import Iterable

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    Modifier,
    PointStruct,
    PayloadSchemaType,
    SparseVector,
    SparseVectorParams,
    VectorParams,
)

from app.indexing.embedding import DenseEncoder, SparseEncoder
from app.indexing.normalizer import IndexedDocument

LANGS = ("ar", "id", "en")
ID_NAMESPACE = uuid.NAMESPACE_URL


def point_id(source_id: str) -> str:
    return str(uuid.uuid5(ID_NAMESPACE, f"islamic-rag:{source_id}"))


@dataclass
class IndexStats:
    points: int = 0
    dense_counts: dict[str, int] = field(default_factory=dict)
    sparse_counts: dict[str, int] = field(default_factory=dict)


def ensure_collection(
    client: QdrantClient, name: str, dense_dim: int, recreate: bool = True
) -> None:
    if recreate and client.collection_exists(name):
        client.delete_collection(name)
    if not client.collection_exists(name):
        client.create_collection(
            collection_name=name,
            vectors_config={
                f"dense_{lang}": VectorParams(size=dense_dim, distance=Distance.COSINE)
                for lang in LANGS
            },
            sparse_vectors_config={
                f"sparse_{lang}": SparseVectorParams(modifier=Modifier.IDF)
                for lang in LANGS
            },
        )
    payload_schema = client.get_collection(name).payload_schema
    for field_name in ("source_type", "sources"):
        if field_name not in payload_schema:
            client.create_payload_index(
                name, field_name=field_name, field_schema=PayloadSchemaType.KEYWORD
            )


def index_documents(
    client: QdrantClient,
    name: str,
    docs: Iterable[IndexedDocument],
    dense: DenseEncoder,
    sparse: SparseEncoder,
    batch_size: int = 256,
    recreate: bool = True,
) -> IndexStats:
    ensure_collection(client, name, dense.dim, recreate=recreate)
    stats = IndexStats(
        dense_counts={f"dense_{lang}": 0 for lang in LANGS},
        sparse_counts={f"sparse_{lang}": 0 for lang in LANGS},
    )
    batch: list[IndexedDocument] = []
    for doc in docs:
        batch.append(doc)
        if len(batch) >= batch_size:
            _upsert(client, name, batch, dense, sparse, stats)
            batch = []
    if batch:
        _upsert(client, name, batch, dense, sparse, stats)
    return stats


def _upsert(
    client: QdrantClient,
    name: str,
    batch: list[IndexedDocument],
    dense: DenseEncoder,
    sparse: SparseEncoder,
    stats: IndexStats,
) -> None:
    lang_positions = {
        lang: [i for i, doc in enumerate(batch) if getattr(doc, f"search_{lang}")]
        for lang in LANGS
    }
    dense_by_pos: dict[int, dict[str, list[float]]] = {}
    sparse_by_pos: dict[int, dict[str, SparseVector]] = {}
    for lang, positions in lang_positions.items():
        texts = [getattr(batch[i], f"search_{lang}") for i in positions]
        dense_out = dense.embed(texts)
        sparse_out = sparse.encode(texts)
        if len(dense_out) != len(texts):
            raise ValueError(
                f"dense encoder {dense.model_name} returned {len(dense_out)} vectors "
                f"for {len(texts)} {lang} texts"
            )
        if len(sparse_out) != len(texts):
            raise ValueError(
                f"sparse encoder {sparse.model_name} returned {len(sparse_out)} encodings "
                f"for {len(texts)} {lang} texts"
            )
        for i, dvec, svec in zip(positions, dense_out, sparse_out):
            dense_by_pos.setdefault(i, {})[f"dense_{lang}"] = dvec
            sparse_by_pos.setdefault(i, {})[f"sparse_{lang}"] = svec
        stats.dense_counts[f"dense_{lang}"] += len(positions)
        stats.sparse_counts[f"sparse_{lang}"] += len(positions)
    points = [
        PointStruct(
            id=point_id(doc.source_id),
            vector={**dense_by_pos.get(i, {}), **sparse_by_pos.get(i, {})},
            payload=doc.model_dump(),
        )
        for i, doc in enumerate(batch)
    ]
    client.upsert(collection_name=name, points=points, wait=True)
    stats.points += len(batch)


def validate_index(client: QdrantClient, name: str, expected_points: int) -> bool:
    return client.count(collection_name=name, exact=True).count == expected_points
