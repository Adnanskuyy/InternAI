import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.indexing.embedding import BGE3Dense, DenseEncoder, FastembedBM25, STDense, SparseEncoder
from app.indexing.indexer import LANGS, IndexStats, index_documents, validate_index
from app.indexing.normalizer import IndexedDocument, normalize_sources
from scripts.validate_sources import run_audit

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v2"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_BATCH_SIZE = 256


class BuildError(Exception):
    pass


def build_index(
    client: QdrantClient,
    collection_name: str,
    root: Path,
    config_path: Path,
    batch_size: int = DEFAULT_BATCH_SIZE,
    recreate: bool = True,
    dense: DenseEncoder | None = None,
    sparse: SparseEncoder | None = None,
    normalize_ar: bool = False,
) -> IndexStats:
    root = Path(root)
    config_path = Path(config_path)
    if not run_audit(root, config_path):
        raise BuildError(f"source validation failed for {config_path}; build aborted")
    resolved = load_registry(config_path, root)
    docs: list[IndexedDocument] = list(normalize_sources(resolved, normalize_ar=normalize_ar))
    expected_counts = {
        f"search_{lang}": sum(1 for doc in docs if getattr(doc, f"search_{lang}"))
        for lang in LANGS
    }
    dense = dense if dense is not None else STDense()
    sparse = sparse if sparse is not None else FastembedBM25()
    stats = index_documents(
        client, collection_name, docs, dense, sparse,
        batch_size=batch_size, recreate=recreate,
    )
    if stats.points != len(docs):
        raise BuildError(
            f"point count mismatch: indexed {stats.points}, normalized {len(docs)}"
        )
    for lang in LANGS:
        expected = expected_counts[f"search_{lang}"]
        dense_actual = stats.dense_counts[f"dense_{lang}"]
        sparse_actual = stats.sparse_counts[f"sparse_{lang}"]
        if dense_actual != expected:
            raise BuildError(
                f"dense_{lang} vector count mismatch: index reported {dense_actual}, "
                f"expected {expected} (docs with non-empty search_{lang})"
            )
        if sparse_actual != expected:
            raise BuildError(
                f"sparse_{lang} vector count mismatch: index reported {sparse_actual}, "
                f"expected {expected} (docs with non-empty search_{lang})"
            )
    if not validate_index(client, collection_name, expected_points=stats.points):
        raise BuildError(
            f"index verification failed: collection '{collection_name}' does not hold "
            f"{stats.points} points"
        )
    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate, embed, and index Islamic sources into Qdrant")
    parser.add_argument("--url", default=os.environ.get("QDRANT_URL", DEFAULT_URL))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--no-recreate", action="store_true")
    parser.add_argument(
        "--normalize-ar", action="store_true",
        help="apply light Arabic normalization to search_ar at index time (W4.2)",
    )
    parser.add_argument(
        "--dense-model", choices=("e5-base", "bge-m3"), default="e5-base",
        help="dense encoder: e5-base (768-dim, prefixed) or bge-m3 (1024-dim, no prefixes)",
    )
    args = parser.parse_args(argv)

    if not run_audit(Path(args.source_root), Path(args.config)):
        print("[build] ERROR: source validation failed; build aborted")
        return 1

    try:
        client = QdrantClient(url=args.url)
    except (ApiException, OSError) as exc:
        print(f"[build] ERROR: cannot connect to Qdrant at {args.url} ({type(exc).__name__})")
        return 1

    try:
        dense = STDense() if args.dense_model == "e5-base" else BGE3Dense()
        stats = build_index(
            client, args.collection, Path(args.source_root), Path(args.config),
            batch_size=args.batch_size, recreate=not args.no_recreate,
            dense=dense,
            normalize_ar=args.normalize_ar,
        )
    except BuildError as exc:
        print(f"[build] ERROR: {exc}")
        return 1
    except (ApiException, OSError) as exc:
        print(f"[build] ERROR: Qdrant at {args.url} unreachable ({type(exc).__name__})")
        return 1

    print(
        f"[build] collection={args.collection} points={stats.points} "
        f"dense_ar={stats.dense_counts['dense_ar']} dense_id={stats.dense_counts['dense_id']} "
        f"dense_en={stats.dense_counts['dense_en']} sparse_ar={stats.sparse_counts['sparse_ar']} "
        f"sparse_id={stats.sparse_counts['sparse_id']} sparse_en={stats.sparse_counts['sparse_en']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
