import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient, models

from app.indexing.indexer import Indexer
from app.retrieval.bm25 import BM25Tokenizer


def migrate_collection(client, *, collection: str, sparse_encoder, vector_size: int = 768, batch_size: int = 256, force: bool = False) -> dict:
    if not client.collection_exists(collection):
        raise RuntimeError(f"collection {collection} does not exist")
    cfg = client.get_collection(collection).config.params.vectors
    if isinstance(cfg, dict) and "dense" in cfg and not force:
        raise RuntimeError(f"collection {collection} already has named vectors; pass force=True to re-migrate")

    points = []
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=collection,
            limit=batch_size,
            offset=offset,
            with_vectors=True,
            with_payload=True,
        )
        points.extend(page)
        if offset is None:
            break
    if not points:
        raise RuntimeError(f"collection {collection} is empty; nothing to migrate")

    for p in points:
        search_text = (p.payload or {}).get("search_text")
        if not search_text:
            raise RuntimeError(f"point {p.id} is missing search_text; cannot build sparse vectors")

    sparse_vectors = []
    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        texts = [p.payload["search_text"] for p in batch]
        sparse_vectors.extend(sparse_encoder.encode_documents(texts, batch_size=batch_size))

    client.delete_collection(collection)
    indexer = Indexer(client, collection=collection, vector_size=vector_size)
    indexer.ensure_collection()

    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        client.upsert(
            collection_name=collection,
            points=[
                models.PointStruct(id=p.id, vector={"dense": p.vector}, payload=p.payload)
                for p in batch
            ],
        )

    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        batch_sparse = sparse_vectors[i : i + batch_size]
        client.update_vectors(
            collection_name=collection,
            points=[
                models.PointVectors(id=p.id, vector={"sparse": sv})
                for p, sv in zip(batch, batch_sparse)
            ],
        )

    total = client.count(collection, exact=True).count
    spots = client.retrieve(collection, ids=[points[0].id, points[-1].id], with_vectors=True)
    return {
        "total": total,
        "dense": all("dense" in spot.vector for spot in spots),
        "sparse": all("sparse" in spot.vector for spot in spots),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate the production collection to named dense+sparse vectors.")
    parser.add_argument("--qdrant-config", default=PROJECT_ROOT / "config" / "qdrant.json", type=Path)
    parser.add_argument("--batch-size", type=int, default=256)
    parser.add_argument("--force", action="store_true", help="re-migrate even if named vectors exist")
    args = parser.parse_args()

    qdrant_cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    try:
        result = migrate_collection(
            client,
            collection=qdrant_cfg["collection"],
            sparse_encoder=BM25Tokenizer(),
            vector_size=qdrant_cfg["vector_size"],
            batch_size=args.batch_size,
            force=args.force,
        )
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"migrated {qdrant_cfg['collection']}: total={result['total']} dense={result['dense']} sparse={result['sparse']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
