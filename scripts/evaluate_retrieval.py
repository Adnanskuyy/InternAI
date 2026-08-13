import argparse
import json
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.indexing.embedding import MultilingualE5Embedder
from app.indexing.indexer import Indexer
from app.registry import enabled_sources
from app.retrieval.expansion import SynonymExpander
from app.retrieval.metrics import mrr_at_k, recall_at_k
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import Retriever

EXPECTED_TOTAL = 19_749


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _snip(text: str | None, limit: int = 60) -> str:
    if not text:
        return ""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _esc(text: str) -> str:
    return text.replace("|", "\\|")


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


def _build_collection(client, key, spec, base_collection, production_model_id, sources, rebuild, batch_size):
    collection = base_collection if spec.model_id == production_model_id else f"{base_collection}-{key}"
    exists = client.collection_exists(collection)
    if exists and not rebuild:
        return collection, False
    print(f"building collection {collection} with {spec.model_id} ...", flush=True)
    embedder = MultilingualE5Embedder(model_name=spec.model_id)
    indexer = Indexer(client, collection=collection, vector_size=spec.dim)
    indexer.build(
        sources, embedder, rebuild=rebuild, batch_size=batch_size,
        progress=lambda source_key, done, total: (
            print(f"  {source_key}: {done}", flush=True)
            if done % (batch_size * 20) < batch_size else None
        ),
    )
    return collection, True


def _first_hit_rank(hits, expected: set[str]):
    for h in hits:
        if h.source_id in expected:
            return h.rank
    return None


def _print_terminal(models, variants, summaries, questions, results):
    for variant in variants:
        print(f"\nSummary ({variant} queries):")
        print(f"  {'model':<10} {'recall@5':>9} {'recall@10':>10} {'MRR@5':>8}")
        for key in models:
            r5, r10, mrr = summaries[(key, variant)]
            print(f"  {key:<10} {r5:>9.3f} {r10:>10.3f} {mrr:>8.3f}")
    print("\nPer-question first-hit rank (base/expanded; '-' = miss):")
    for q in questions:
        expected = set(q["expected"])
        parts = [f"{q['id']} [{q['language']}] {q['question'][:44]}"]
        for key in models:
            if len(variants) == 2:
                rb = _first_hit_rank(results[(key, "base")][q["id"]], expected)
                re_ = _first_hit_rank(results[(key, "expanded")][q["id"]], expected)
                parts.append(f"{key}={rb}/{re_}")
            else:
                r = _first_hit_rank(results[(key, variants[0])][q["id"]], expected)
                parts.append(f"{key}={r}")
        print("  " + " | ".join(parts))


def _write_report(path, models, variants, summaries, questions, results, top_k, expansion_mode):
    lines = [
        f"# Retrieval Evaluation — {date.today().isoformat()}",
        "",
        f"- Models: {', '.join(models)} (top-k: {top_k})",
        f"- Questions: {len(questions)}",
        f"- Expansion: {expansion_mode}",
        "",
    ]
    for variant in variants:
        lines += [f"## Summary ({variant} queries)", "", "| model | recall@5 | recall@10 | MRR@5 |", "|---|---|---|---|"]
        for key in models:
            r5, r10, mrr = summaries[(key, variant)]
            lines.append(f"| {key} | {r5:.3f} | {r10:.3f} | {mrr:.3f} |")
        lines.append("")
    for q in questions:
        lines += [f"## {q['id']} [{q['language']}] {q['question']}", "", f"Expected: {', '.join(q['expected'])}"]
        for key in models:
            for variant in variants:
                lines += ["", f"### {key} ({variant})", "", "| rank | score | source | reference | text | translation |", "|---|---|---|---|---|---|"]
                for h in results[(key, variant)][q["id"]]:
                    translation = h.indonesian or h.english or ""
                    lines.append(
                        f"| {h.rank} | {h.score:.4f} | {_esc(h.source_name)} | {_esc(h.reference)} | {_esc(_snip(h.arabic))} | {_esc(_snip(translation))} |"
                    )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate retrieval across embedding models.")
    parser.add_argument("--questions", type=Path, default=PROJECT_ROOT / "evaluation" / "questions.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config" / "sources.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--models", default=",".join(MODEL_CATALOG))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--expansion", choices=("compare", "none", "expanded"), default="compare",
                        help="compare: base + expanded queries; none: base only; expanded: expanded only")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--rebuild", action="store_true", help="rebuild every requested model collection")
    parser.add_argument("--batch-size", type=int, default=64)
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
    if not (20 <= len(questions) <= 30):
        print(f"warning: expected 20-30 questions, found {len(questions)}")
    for q in questions:
        for field in ("id", "language", "question", "expected"):
            if field not in q:
                print(f"error: question missing field {field!r}: {q}", file=sys.stderr)
                return 1

    sources = enabled_sources(args.config)
    base_collection = qdrant_cfg["collection"]
    production_model_id = qdrant_cfg["embedding_model"]

    collections: dict[str, str] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        collection, _ = _build_collection(
            client, key, spec, base_collection, production_model_id, sources, args.rebuild, args.batch_size
        )
        count = client.count(collection, exact=True).count
        if count != EXPECTED_TOTAL:
            print(f"warning: collection {collection} has {count} points, expected {EXPECTED_TOTAL}")
        collections[key] = collection

    known_ids = _collect_source_ids(client, collections[model_keys[0]])
    for q in questions:
        for expected_id in q["expected"]:
            if expected_id not in known_ids:
                print(f"warning: {q['id']}: expected id {expected_id} not found in index")

    expander = SynonymExpander(args.synonyms) if args.expansion != "none" else None
    variants = {"none": ["base"], "expanded": ["expanded"], "compare": ["base", "expanded"]}[args.expansion]

    results: dict[tuple[str, str], dict[str, list]] = {}
    summaries: dict[tuple[str, str], tuple[float, float, float]] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        embedder = MultilingualE5Embedder(model_name=spec.model_id)
        retriever = Retriever(client, collection=collections[key], embedder=embedder, spec=spec)
        for variant in variants:
            hits_by_q = {}
            for q in questions:
                query = expander.expand(q["question"]) if variant == "expanded" else q["question"]
                hits_by_q[q["id"]] = retriever.search(query, top_k=args.top_k)
            results[(key, variant)] = hits_by_q
            rows = [_metrics_for(hits_by_q[q["id"]], set(q["expected"]), args.top_k) for q in questions]
            summaries[(key, variant)] = (
                sum(r[0] for r in rows) / len(rows),
                sum(r[1] for r in rows) / len(rows),
                sum(r[2] for r in rows) / len(rows),
            )

    _print_terminal(model_keys, variants, summaries, questions, results)
    report = args.report or (
        PROJECT_ROOT / "evaluation" / "reports" / f"{date.today().isoformat()}-{'-'.join(model_keys)}-{args.expansion}.md"
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    _write_report(report, model_keys, variants, summaries, questions, results, args.top_k, args.expansion)
    print(f"\nreport written: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
