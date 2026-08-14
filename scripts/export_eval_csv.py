import argparse
import csv
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.indexing.embedding import MultilingualE5Embedder
from app.retrieval.expansion import SynonymExpander
from app.retrieval.metrics import mrr_at_k, recall_at_k
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import Retriever

EXPECTED_TOTAL = 19_749

HITS_HEADER = [
    "question_id", "language", "question", "expected_ids", "expansion",
    "rank", "score", "source_key", "source_id", "source_type", "source_name",
    "reference", "arabic", "indonesian", "english", "is_expected_hit",
]


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def hit_to_row(question: dict, expansion: str, hit, expected: set[str]) -> list:
    return [
        question["id"],
        question["language"],
        question["question"],
        ";".join(question["expected"]),
        expansion,
        hit.rank,
        f"{hit.score:.6f}",
        hit.source_key,
        hit.source_id,
        hit.source_type,
        hit.source_name,
        hit.reference,
        hit.arabic or "",
        hit.indonesian or "",
        hit.english or "",
        "yes" if hit.source_id in expected else "no",
    ]


def write_hits_csv(path: Path, rows: list[list]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(HITS_HEADER)
        writer.writerows(rows)


def write_summary_csv(path: Path, rows: list[list]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["section", "label", "value"])
        writer.writerows(rows)


def _collect_source_ids(client, collection: str) -> set[str]:
    ids: set[str] = set()
    offset = None
    while True:
        page, offset = client.scroll(
            collection_name=collection,
            limit=1000,
            offset=offset,
            with_payload=["source_id"],
        )
        for point in page:
            ids.add(point.payload["source_id"])
        if offset is None:
            return ids


def _metrics_for(hits, expected: set[str], top_k: int) -> tuple[float, float, float]:
    ranked = [h.source_id for h in hits]
    return (
        recall_at_k(ranked, expected, 5),
        recall_at_k(ranked, expected, top_k),
        mrr_at_k(ranked, expected, 5),
    )


def _run_tests() -> dict[str, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-m", "not slow"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        timeout=600,
    )
    tail = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr.strip()
    match = re.search(r"(\d+) passed", tail)
    passed = match.group(1) if match else "?"
    match = re.search(r"(\d+) skipped", tail)
    skipped = match.group(1) if match else "0"
    match = re.search(r"(\d+) deselected", tail)
    deselected = match.group(1) if match else "0"
    match = re.search(r"(\d+) failed", tail)
    failed = match.group(1) if match else "0"
    return {"passed": passed, "skipped": skipped, "deselected": deselected, "failed": failed}


def _language_hit_rates(questions, results: dict[str, dict[str, list]], variants: list[str]) -> list[list]:
    rows = []
    for variant in variants:
        per_lang: dict[str, list[bool]] = {}
        for q in questions:
            hits = results[variant][q["id"]]
            ranked = [h.source_id for h in hits]
            hits_found = set(ranked) & set(q["expected"])
            per_lang.setdefault(q["language"], []).append(bool(hits_found))
        for lang, flags in sorted(per_lang.items()):
            total = len(flags)
            hit_count = sum(flags)
            rows.append(["language", f"{lang}/{variant}", f"{hit_count}/{total} ({hit_count / total:.3f})"])
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Export retrieval eval results (hits + summary) to CSV.")
    parser.add_argument("--questions", type=Path, default=PROJECT_ROOT / "evaluation" / "questions.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--models", default="e5-base")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "evaluation" / "results")
    parser.add_argument("--with-tests", action="store_true",
                        help="run the pytest fast suite and include counts in the summary CSV")
    args = parser.parse_args()

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    model_keys = [k.strip() for k in args.models.split(",") if k.strip()]
    for key in model_keys:
        if key not in MODEL_CATALOG:
            print(f"error: unknown model key {key!r}; known: {', '.join(MODEL_CATALOG)}", file=sys.stderr)
            return 1

    questions = _read_json(args.questions)
    for q in questions:
        for field in ("id", "language", "question", "expected"):
            if field not in q:
                print(f"error: question missing field {field!r}: {q}", file=sys.stderr)
                return 1

    production_model_id = qdrant_cfg["embedding_model"]
    base_collection = qdrant_cfg["collection"]
    collections: dict[str, str] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        collection = base_collection if spec.model_id == production_model_id else f"{base_collection}-{key}"
        if not client.collection_exists(collection):
            print(f"error: collection {collection} does not exist; build it first with scripts/build_index.py or evaluate_retrieval.py", file=sys.stderr)
            return 1
        count = client.count(collection, exact=True).count
        if count != EXPECTED_TOTAL:
            print(f"error: collection {collection} has {count} points, expected {EXPECTED_TOTAL}", file=sys.stderr)
            return 1
        collections[key] = collection

    known_ids = _collect_source_ids(client, collections[model_keys[0]])
    for q in questions:
        for expected_id in q["expected"]:
            if expected_id not in known_ids:
                print(f"warning: {q['id']}: expected id {expected_id} not found in index")

    expander = SynonymExpander(args.synonyms)
    variants = ["base", "expanded"]

    results: dict[str, dict[str, list]] = {}
    summaries: dict[str, tuple[float, float, float]] = {}
    hit_rows: list[list] = []
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        embedder = MultilingualE5Embedder(model_name=spec.model_id)
        retriever = Retriever(client, collection=collections[key], embedder=embedder, spec=spec)
        for variant in variants:
            hits_by_q = {}
            for q in questions:
                query = expander.expand(q["question"]) if variant == "expanded" else q["question"]
                hits = retriever.search(query, top_k=args.top_k)
                hits_by_q[q["id"]] = hits
                expected = set(q["expected"])
                for h in hits:
                    hit_rows.append(hit_to_row(q, variant, h, expected))
            results[variant] = hits_by_q
            rows = [_metrics_for(hits_by_q[q["id"]], set(q["expected"]), args.top_k) for q in questions]
            summaries[variant] = (
                sum(r[0] for r in rows) / len(rows),
                sum(r[1] for r in rows) / len(rows),
                sum(r[2] for r in rows) / len(rows),
            )
            print(f"{key} {variant}: recall@5={summaries[variant][0]:.3f} recall@10={summaries[variant][1]:.3f} MRR@5={summaries[variant][2]:.3f}", flush=True)

    summary_rows: list[list] = []
    for variant in variants:
        r5, r10, mrr = summaries[variant]
        summary_rows.append(["metrics", f"{'-'.join(model_keys)}/{variant} recall@5", f"{r5:.3f}"])
        summary_rows.append(["metrics", f"{'-'.join(model_keys)}/{variant} recall@10", f"{r10:.3f}"])
        summary_rows.append(["metrics", f"{'-'.join(model_keys)}/{variant} MRR@5", f"{mrr:.3f}"])
    summary_rows += _language_hit_rates(questions, results, variants)
    if args.with_tests:
        test_counts = _run_tests()
        summary_rows.append(["tests", "pytest -q -m 'not slow' passed", test_counts["passed"]])
        summary_rows.append(["tests", "pytest skipped", test_counts["skipped"]])
        summary_rows.append(["tests", "pytest deselected", test_counts["deselected"]])
        summary_rows.append(["tests", "pytest failed", test_counts["failed"]])

    args.out.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    models_tag = "-".join(model_keys)
    hits_path = args.out / f"{stamp}-{models_tag}-hits.csv"
    summary_path = args.out / f"{stamp}-{models_tag}-summary.csv"
    write_hits_csv(hits_path, hit_rows)
    write_summary_csv(summary_path, summary_rows)
    print(f"hits written: {hits_path} ({len(hit_rows)} rows)")
    print(f"summary written: {summary_path} ({len(summary_rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
