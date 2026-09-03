import argparse
import csv
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.indexing.embedding import FastembedBM25, STDense
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from app.retrieval.sparse import BM25Retriever
from evaluation.metrics import (
    exact_reference_accuracy,
    hit_rate,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v2"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_OUT_DIR = "evaluation/results"
DEFAULT_TOP_K = 10
MODES = ("dense", "sparse", "dense+sparse")

def metric_names(top_k: int = DEFAULT_TOP_K) -> tuple[str, ...]:
    # recall@5/precision@5 are always computed at 5; the rest follow top_k.
    names = (
        "recall@5",
        f"recall@{top_k}",
        f"mrr@{top_k}",
        f"ndcg@{top_k}",
        f"hit_rate@{top_k}",
        "precision@5",
    )
    return tuple(dict.fromkeys(names))  # collapse when top_k == 5


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _score_row(retrieved: list[str], expected: list[str], grades: dict, top_k: int) -> dict:
    return {
        "recall@5": recall_at_k(retrieved, expected, 5),
        f"recall@{top_k}": recall_at_k(retrieved, expected, top_k),
        f"mrr@{top_k}": mrr(retrieved, expected, top_k),
        f"ndcg@{top_k}": ndcg_at_k(retrieved, grades, top_k),
        f"hit_rate@{top_k}": hit_rate(retrieved, expected, top_k),
        "precision@5": precision_at_k(retrieved, expected, 5),
    }


def aggregate_by_language(rows: list[dict], top_k: int = DEFAULT_TOP_K) -> dict[str, dict]:
    agg: dict[str, dict] = {}
    names = metric_names(top_k)
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        scored = [_score_row(r["retrieved"], r["expected"], r["grades"], top_k) for r in subset]
        agg[lang] = {name: mean([s[name] for s in scored]) for name in names}
        agg[lang]["questions"] = len(subset)
    return agg


def build_detector(resolved) -> ExactDetector:
    return ExactDetector(build_surah_aliases(resolved), build_bukhari_primary(resolved))


def build_retriever(
    client: QdrantClient,
    collection: str,
    mode: str,
    detector: ExactDetector,
    *,
    sparse_query_transformer=None,
) -> BalancedRetriever:
    dense = STDense() if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense) if dense else None,
        sparse=BM25Retriever(client, collection, sparse) if sparse else None,
        exact=detector,
        paths=tuple(mode.split("+")),
        sparse_query_transformer=sparse_query_transformer,
    )


def _select_scored(questions: list[dict]) -> tuple[list[dict], int]:
    """Keep questions with a non-empty expected list; return (kept, skipped count)."""
    scored = [q for q in questions if q["expected"]]
    return scored, len(questions) - len(scored)


def run_retrieval_eval(
    client: QdrantClient, collection: str, mode: str, top_k: int, detector: ExactDetector
) -> tuple[list[dict], int]:
    questions = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
    retriever = build_retriever(client, collection, mode, detector)
    scored, skipped = _select_scored(questions)
    rows: list[dict] = []
    for q in scored:
        hits = retriever.search(q["question"], lang=q["language"], top_k=top_k)
        rows.append({
            "id": q["id"], "language": q["language"],
            "question": q["question"],
            "retrieved": [h.source_id for h in hits],
            "expected": q["expected"], "grades": q["grades"],
        })
    return rows, skipped


def run_probe_eval(client: QdrantClient, collection: str, detector: ExactDetector) -> list[dict]:
    probes = json.loads(Path("evaluation/reference_queries.json").read_text(encoding="utf-8"))
    from app.indexing.indexer import point_id

    results = []
    for probe in probes:
        matches = {m.source_id for m in detector.detect(probe["query"])}
        resolved_ids = set()
        for sid in matches:
            if client.retrieve(collection, ids=[point_id(sid)], with_payload=False):
                resolved_ids.add(sid)
        positive = not probe["negative"]
        detected = (probe["expected_source_id"] in matches) if positive else bool(matches)
        validated = (probe["expected_source_id"] in resolved_ids) if positive else not resolved_ids
        results.append({**probe, "detected": detected, "validated": validated})
    return results


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Week 3 retrieval baseline evaluation (§27)")
    parser.add_argument("--mode", choices=MODES, default="dense")
    parser.add_argument("--url", default=os.environ.get("QDRANT_URL", DEFAULT_URL))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    try:
        client = QdrantClient(url=args.url, timeout=5)
    except (ApiException, OSError) as exc:
        print(f"[eval] ERROR: cannot connect to Qdrant at {args.url} ({type(exc).__name__})")
        return 1

    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    rows, skipped = run_retrieval_eval(client, args.collection, args.mode, args.top_k, detector)
    probes = run_probe_eval(client, args.collection, detector)
    agg = aggregate_by_language(rows, top_k=args.top_k)
    tag = date.today().isoformat()
    slug = args.mode.replace("+", "-")
    names = metric_names(args.top_k)

    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-{slug}-summary.csv",
        ["language", "questions", *names],
        [{"language": lang, **vals} for lang, vals in agg.items()],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-{slug}-per-question.csv",
        ["id", "language", "retrieved", "expected", *names],
        [
            {"id": r["id"], "language": r["language"],
             "retrieved": " ".join(r["retrieved"]), "expected": " ".join(r["expected"]),
             **_score_row(r["retrieved"], r["expected"], r["grades"], args.top_k)}
            for r in rows
        ],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-w3-baseline-{slug}-exact-ref.csv",
        ["id", "query", "expected_source_id", "detected", "validated"],
        [{k: p[k] for k in ("id", "query", "expected_source_id", "detected", "validated")}
         for p in probes],
    )

    print(f"[eval] mode={args.mode} collection={args.collection} questions={len(rows)} "
          f"skipped_no_answer={skipped} (refusal/out-of-scope -> W7)")
    recall_key, mrr_key, ndcg_key = f"recall@{args.top_k}", f"mrr@{args.top_k}", f"ndcg@{args.top_k}"
    for lang, vals in agg.items():
        print(f"[eval] {lang}: {recall_key}={vals[recall_key]:.3f} {ndcg_key}={vals[ndcg_key]:.3f} "
              f"{mrr_key}={vals[mrr_key]:.3f} questions={vals['questions']}")
    positives = [p["detected"] for p in probes if not p["negative"]]
    print(f"[eval] exact-ref detection-only (positive probes)={exact_reference_accuracy(positives):.3f} "
          f"validated (all probes)={exact_reference_accuracy([p['validated'] for p in probes]):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
