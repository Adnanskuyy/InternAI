import argparse
import csv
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
from app.retrieval.metrics import mrr_at_k, ndcg_at_k, recall_at_k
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


def _metrics_for(hits, grades: dict[str, int], top_k: int) -> tuple[float, float, float, float, float]:
    ranked = [h.source_id for h in hits]
    return (
        recall_at_k(ranked, set(grades), 5),
        recall_at_k(ranked, set(grades), top_k),
        mrr_at_k(ranked, set(grades), 5),
        ndcg_at_k(ranked, grades, 5),
        ndcg_at_k(ranked, grades, top_k),
    )


def _build_collection(client, key, spec, base_collection, production_model_id, sources, rebuild, batch_size, sparse_encoder=None):
    collection = base_collection if spec.model_id == production_model_id else f"{base_collection}-{key}"
    exists = client.collection_exists(collection)
    if exists and not rebuild:
        return collection, False
    print(f"building collection {collection} with {spec.model_id} ...", flush=True)
    embedder = MultilingualE5Embedder(model_name=spec.model_id)
    indexer = Indexer(client, collection=collection, vector_size=spec.dim)
    indexer.build(
        sources, embedder, sparse_encoder=sparse_encoder, rebuild=rebuild, batch_size=batch_size,
        progress=lambda source_key, done, total: print(f"  {source_key}: {done}", flush=True),
    )
    return collection, True


def _first_hit_rank(hits, expected: set[str]):
    for h in hits:
        if h.source_id in expected:
            return h.rank
    return None


def _run_label(key: str, variant: str) -> str:
    if key == "hybrid":
        return "hybrid (BM25+RRF)"
    if key == "hybrid-rerank":
        return "hybrid+rerank (cross-encoder)"
    if variant == "expanded":
        return f"{key} (expanded)"
    return f"{key} (base)"


def _print_terminal(runs, summaries, questions, results, top_k):
    print("\nSummary (A/B):")
    print(f"  {'run':<24} {'recall@5':>9} {'recall@10':>10} {'MRR@5':>8} {'nDCG@5':>8} {'nDCG@10':>9}")
    for key, variant in runs:
        r5, r10, mrr, nd5, nd10 = summaries[(key, variant)]
        print(f"  {_run_label(key, variant):<24} {r5:>9.3f} {r10:>10.3f} {mrr:>8.3f} {nd5:>8.3f} {nd10:>9.3f}")
    print("\nPer-language means:")
    for language in ("id", "en", "ar"):
        subset = [q for q in questions if q["language"] == language]
        if not subset:
            continue
        parts = [f"{language} (n={len(subset)})"]
        for key, variant in runs:
            values = [
                _metrics_for(results[(key, variant)][q["id"]], q["_grades"], top_k)
                for q in subset
            ]
            n = len(values)
            means = tuple(sum(v[i] for v in values) / n for i in range(5))
            label = _run_label(key, variant)
            parts.append(f"{label}: r10={means[1]:.3f} mrr={means[2]:.3f} ndcg10={means[4]:.3f}")
        print("  " + " | ".join(parts))
    print("\nPer-question first-hit rank ('-' = miss):")
    for q in questions:
        expected = set(q["expected"])
        parts = [f"{q['id']} [{q['language']}] {q['question'][:44]}"]
        for key, variant in runs:
            r = _first_hit_rank(results[(key, variant)][q["id"]], expected)
            col = "hybrid" if key == "hybrid" else f"{key}{'/e' if variant == 'expanded' else ''}"
            parts.append(f"{col}={r}")
        print("  " + " | ".join(parts))


def _write_report(path, runs, summaries, questions, results, top_k, expansion_mode, exact_smoke):
    lines = [
        f"# Retrieval Evaluation — {date.today().isoformat()}",
        "",
        f"- Runs: {', '.join(_run_label(k, v) for k, v in runs)} (top-k: {top_k})",
        f"- Questions: {len(questions)}",
        f"- Expansion: {expansion_mode}",
        "",
        "## Summary (A/B)",
        "",
        "| run | recall@5 | recall@10 | MRR@5 | nDCG@5 | nDCG@10 |",
        "|---|---|---|---|---|---|",
    ]
    for key, variant in runs:
        r5, r10, mrr, nd5, nd10 = summaries[(key, variant)]
        lines.append(f"| {_run_label(key, variant)} | {r5:.3f} | {r10:.3f} | {mrr:.3f} | {nd5:.3f} | {nd10:.3f} |")
    lines += ["", "## Per-language means", ""]
    for language in ("id", "en", "ar"):
        subset = [q for q in questions if q["language"] == language]
        if not subset:
            continue
        lines.append(f"### {language} (n={len(subset)})", )
        for key, variant in runs:
            values = [
                _metrics_for(results[(key, variant)][q["id"]], q["_grades"], top_k)
                for q in subset
            ]
            n = len(values)
            means = tuple(sum(v[i] for v in values) / n for i in range(5))
            label = _run_label(key, variant)
            lines.append(f"- {label}: recall@5={means[0]:.3f}, recall@10={means[1]:.3f}, MRR@5={means[2]:.3f}, nDCG@5={means[3]:.3f}, nDCG@10={means[4]:.3f}")
        lines.append("")
    if exact_smoke:
        lines += ["", "## Exact reference detection smoke", "", "| query | exact hits (rank 0) |", "|---|---|"]
        for probe, hits in exact_smoke:
            cell = "; ".join(f"{h.source_id} — {h.reference}" for h in hits) or "none"
            lines.append(f"| {_esc(probe)} | {_esc(cell)} |")
    for q in questions:
        grades = ", ".join(f"{sid}={grade}" for sid, grade in q["_grades"].items())
        lines += [
            f"## {q['id']} [{q['language']}] {q['question']}",
            "",
            f"Expected: {', '.join(q['expected'])} | Grades: {grades}",
        ]
        for key, variant in runs:
            lines += ["", f"### {_run_label(key, variant)}", "", "| rank | score | source | reference | text | translation |", "|---|---|---|---|---|---|"]
            for h in results[(key, variant)][q["id"]]:
                translation = h.indonesian or h.english or ""
                lines.append(
                    f"| {h.rank} | {h.score:.4f} | {_esc(h.source_name)} | {_esc(h.reference)} | {_esc(_snip(h.arabic))} | {_esc(_snip(translation))} |"
                )
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Evaluate retrieval across embedding models.")
    parser.add_argument("--questions", type=Path, default=PROJECT_ROOT / "evaluation" / "questions.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config" / "sources.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--models", default=",".join(MODEL_CATALOG))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--mode", choices=("dense", "hybrid", "both"), default="both",
                        help="dense: baseline only; hybrid: BM25+RRF only; both: A/B comparison")
    parser.add_argument("--expansion", choices=("compare", "none", "expanded"), default="compare")
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--rerank", action="store_true",
                        help="add a hybrid+rerank run using a cross-encoder")
    parser.add_argument("--rerank-model", default="BAAI/bge-reranker-base")
    args = parser.parse_args()

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    model_keys = [k.strip() for k in args.models.split(",") if k.strip()]
    unknown = [k for k in model_keys if k not in MODEL_CATALOG]
    if unknown:
        print(f"error: unknown models: {', '.join(unknown)}. available: {', '.join(MODEL_CATALOG)}", file=sys.stderr)
        return 1

    questions = _read_json(args.questions)
    if not (20 <= len(questions) <= 30):
        print(f"warning: expected 20-30 questions, found {len(questions)}")
    for q in questions:
        for field in ("id", "language", "question", "expected"):
            if field not in q:
                print(f"error: question missing field {field!r}", file=sys.stderr)
                return 1

    sources = enabled_sources(args.config)
    base_collection = qdrant_cfg["collection"]
    production_model_id = qdrant_cfg["embedding_model"]
    production_key = next(k for k, v in MODEL_CATALOG.items() if v.model_id == production_model_id)
    include_hybrid = args.mode in ("hybrid", "both")
    if args.rerank and not include_hybrid:
        print("warning: --rerank requires hybrid mode (--mode both or hybrid); ignoring")
    if include_hybrid:
        non_prod = [k for k in model_keys if MODEL_CATALOG[k].model_id != production_model_id]
        if non_prod:
            print(f"warning: hybrid mode uses the production collection only; ignoring models: {', '.join(non_prod)}")
            model_keys = [production_key]

    hybrid_sparse = None
    if include_hybrid:
        from app.retrieval.bm25 import BM25Tokenizer

        hybrid_sparse = BM25Tokenizer()

    collections: dict[str, str] = {}
    for key in model_keys:
        spec = MODEL_CATALOG[key]
        needs_sparse = include_hybrid and spec.model_id == production_model_id
        collection, _ = _build_collection(
            client, key, spec, base_collection, production_model_id, sources, args.rebuild, args.batch_size,
            sparse_encoder=hybrid_sparse if needs_sparse else None,
        )
        total = client.count(collection, exact=True).count
        if total != EXPECTED_TOTAL:
            print(f"warning: collection {collection} has {total} points, expected {EXPECTED_TOTAL}")
        collections[key] = collection

    known_ids = _collect_source_ids(client, collections[model_keys[0]])
    for q in questions:
        missing = [sid for sid in q["expected"] if sid not in known_ids]
        if missing:
            print(f"warning: {q['id']}: expected ids missing from index: {', '.join(missing)}")
    for q in questions:
        grades = q.get("grades") or {sid: 3 for sid in q["expected"]}
        q["_grades"] = grades
        unknown = [sid for sid in grades if sid not in known_ids]
        if unknown:
            print(f"warning: {q['id']}: graded ids missing from index: {', '.join(unknown)}")

    expander = SynonymExpander(args.synonyms) if args.expansion != "none" else None

    hybrid_retriever = None
    if include_hybrid:
        from app.retrieval.exact import ExactDetector
        from app.retrieval.hybrid import HybridRetriever

        hybrid_retriever = HybridRetriever(
            client,
            collection=collections[production_key],
            embedder=MultilingualE5Embedder(model_name=production_model_id),
            spec=MODEL_CATALOG[production_key],
            sparse_encoder=hybrid_sparse,
            detector=ExactDetector.from_index(client, collections[production_key]),
            expander=expander,
        )

    reranked_retriever = None
    if include_hybrid and args.rerank:
        from app.retrieval.reranked import RerankedRetriever
        from app.retrieval.reranker import CrossEncoderReranker

        reranked_retriever = RerankedRetriever(
            hybrid_retriever,
            CrossEncoderReranker(model_name=args.rerank_model),
            candidate_k=50,
        )

    variants = {"none": ["base"], "expanded": ["expanded"], "compare": ["base", "expanded"]}[args.expansion]
    runs: list[tuple[str, str]] = [(key, variant) for key in model_keys for variant in variants]
    if include_hybrid:
        runs.append(("hybrid", "base"))
        if args.rerank:
            runs.append(("hybrid-rerank", "base"))

    results: dict[tuple[str, str], dict[str, list]] = {}
    summaries: dict[tuple[str, str], tuple[float, float, float, float, float]] = {}
    retriever_cache: dict[str, Retriever] = {}
    for key, variant in runs:
        hits_by_q = {}
        for q in questions:
            if key == "hybrid":
                hits_by_q[q["id"]] = hybrid_retriever.search(q["question"], top_k=args.top_k)
            elif key == "hybrid-rerank":
                hits_by_q[q["id"]] = reranked_retriever.search(q["question"], top_k=args.top_k)
            else:
                if key not in retriever_cache:
                    spec = MODEL_CATALOG[key]
                    retriever_cache[key] = Retriever(
                        client, collection=collections[key],
                        embedder=MultilingualE5Embedder(model_name=spec.model_id), spec=spec,
                    )
                query = expander.expand(q["question"]) if variant == "expanded" else q["question"]
                hits_by_q[q["id"]] = retriever_cache[key].search(query, top_k=args.top_k)
        results[(key, variant)] = hits_by_q
        rows = [_metrics_for(hits_by_q[q["id"]], q["_grades"], args.top_k) for q in questions]
        summaries[(key, variant)] = (
            sum(r[0] for r in rows) / len(rows),
            sum(r[1] for r in rows) / len(rows),
            sum(r[2] for r in rows) / len(rows),
            sum(r[3] for r in rows) / len(rows),
            sum(r[4] for r in rows) / len(rows),
        )

    exact_smoke: list[tuple[str, list]] = []
    if include_hybrid:
        for probe in ("QS 2:183", "Al-Baqarah 183", "Surah 5 ayat 6", "QS. 5.6", "HR Bukhari 5", "Bukhari 1"):
            hits = hybrid_retriever.search(probe, top_k=5)
            exact_smoke.append((probe, [h for h in hits if h.rank == 0]))

    _print_terminal(runs, summaries, questions, results, args.top_k)

    report = args.report or (
        PROJECT_ROOT / "evaluation" / "reports" / f"{date.today().isoformat()}-{'-'.join(model_keys)}-{args.mode}-{args.expansion}.md"
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    _write_report(report, runs, summaries, questions, results, args.top_k, args.expansion, exact_smoke)
    print(f"\nreport written: {report}")

    if include_hybrid:
        csv_rows = []
        for (key, variant), (r5, r10, mrr, nd5, nd10) in summaries.items():
            label = _run_label(key, variant)
            csv_rows += [
                ["metrics", f"{label} recall@5", f"{r5:.3f}"],
                ["metrics", f"{label} recall@10", f"{r10:.3f}"],
                ["metrics", f"{label} MRR@5", f"{mrr:.3f}"],
                ["metrics", f"{label} nDCG@5", f"{nd5:.3f}"],
                ["metrics", f"{label} nDCG@10", f"{nd10:.3f}"],
            ]
        csv_path = PROJECT_ROOT / "evaluation" / "results" / f"{date.today().isoformat()}-hybrid-ab-summary.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["section", "label", "value"])
            writer.writerows(csv_rows)
        print(f"A/B summary written: {csv_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
