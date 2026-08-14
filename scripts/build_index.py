import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.indexing.embedding import MultilingualE5Embedder
from app.indexing.indexer import Indexer
from app.registry import enabled_sources
from app.retrieval.bm25 import BM25Tokenizer

EXPECTED_TOTALS = {"quran_id": 6_236, "quran_en": 6_236, "bukhari": 7_277}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the Qdrant index from source_truth.")
    parser.add_argument("--config", default=PROJECT_ROOT / "config" / "sources.json", type=Path)
    parser.add_argument("--qdrant-config", default=PROJECT_ROOT / "config" / "qdrant.json", type=Path)
    parser.add_argument("--rebuild", action="store_true", help="recreate the collection from scratch")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--model", default=None, help="override embedding model id")
    args = parser.parse_args()

    qdrant_cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    client = QdrantClient(url=qdrant_cfg["url"])
    sources = enabled_sources(args.config)

    def progress(source_key: str, done: int, total: int) -> None:
        if done % (10 * args.batch_size) < args.batch_size:
            print(f"  {source_key}: {done}")

    model = args.model or qdrant_cfg["embedding_model"]
    print(f"embedding model: {model}")
    embedder = MultilingualE5Embedder(model_name=model)
    indexer = Indexer(
        client,
        collection=qdrant_cfg["collection"],
        vector_size=qdrant_cfg["vector_size"],
        distance=qdrant_cfg["distance"],
    )
    stats = indexer.build(
        sources, embedder, sparse_encoder=BM25Tokenizer(),
        rebuild=args.rebuild, batch_size=args.batch_size, progress=progress,
    )

    ok = True
    for key, expected in EXPECTED_TOTALS.items():
        got = stats.counts.get(key, 0)
        status = "OK" if got == expected else "FAIL"
        ok &= got == expected
        print(f"{status} {key} ({got} documents, expected {expected})")
    print(f"{'OK' if ok else 'FAIL'} total ({stats.total} points)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
