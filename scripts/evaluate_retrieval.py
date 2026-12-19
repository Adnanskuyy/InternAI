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
from app.indexing.embedding import BGE3Dense, FastembedBM25, STDense
from app.retrieval.balanced import BalancedRetriever
from app.retrieval.dense import DenseRetriever
from app.retrieval.exact import ExactDetector, build_bukhari_primary, build_surah_aliases
from app.retrieval.reranked import RerankedRetriever
from app.retrieval.reranker import CrossEncoderReranker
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
DEFAULT_OUT_DIR = "evaluation/results/v2/week6"
DEFAULT_TOP_K = 10
MODES = ("dense", "sparse", "dense+sparse")
LANG_SOURCES = ("golden", "detected")
EXPANSIONS = ("none", "sparse")
AR_TRANSLATE = ("none", "id", "en")
FUSIONS = ("rrf", "interleave")
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_SYNONYMS = "config/synonyms.json"


def compose_slug(mode: str, lang_source: str, expansion: str, ar_translate: str, norm_ar: str = "off", dense_model: str = "e5-base", fusion: str | None = None, rerank: bool = False) -> str:
    parts = [mode.replace("+", "-")]
    if lang_source == "detected":
        parts.append("detected")
    if expansion == "sparse":
        parts.append("expanded")
    if ar_translate != "none":
        parts.append(f"ar-{ar_translate}")
    if norm_ar == "light":
        parts.append("normlight")
    elif norm_ar == "full":
        parts.append("normfull")
    if dense_model == "bge-m3":
        parts.append("bge3")
    if fusion is not None:
        parts.append(fusion)
    if rerank:
        parts.append("rerank")
    return "-".join(parts)


def routing_lang(question: str, golden: str, lang_source: str) -> str:
    from app.retrieval.language import detect_language
    return detect_language(question) if lang_source == "detected" else golden


def detection_by_language(rows: list[dict]) -> dict[str, float]:
    out: dict[str, float] = {}
    for lang in sorted({r["language"] for r in rows}):
        subset = [r for r in rows if r["language"] == lang]
        out[lang] = sum(1 for r in subset if r["detected_lang"] == r["language"]) / len(subset)
    return out


def collect_ar_texts(questions: list[dict], lang_source: str) -> list[str]:
    from app.retrieval.language import detect_language

    texts: list[str] = []
    for q in questions:
        lang = routing_lang(q["question"], q["language"], lang_source)
        if lang == "ar" and q["question"] not in texts:
            texts.append(q["question"])
    return texts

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
    query_transformer=None,
    norm_ar: str = "off",
    dense_model: str = "e5-base",
    fusion: str | None = None,
) -> BalancedRetriever:
    dense = (STDense() if dense_model == "e5-base" else BGE3Dense()) if "dense" in mode else None
    sparse = FastembedBM25() if "sparse" in mode else None
    # Tier translation: --norm-ar picks ONE tier per run — light normalizes the
    # dense retriever only, full normalizes the BM25 sparse retriever only.
    dense_norm_ar = "light" if norm_ar == "light" else "off"
    sparse_norm_ar = "full" if norm_ar == "full" else "off"
    return BalancedRetriever(
        client, collection,
        dense=DenseRetriever(client, collection, dense, norm_ar=dense_norm_ar) if dense else None,
        sparse=BM25Retriever(client, collection, sparse, norm_ar=sparse_norm_ar) if sparse else None,
        exact=detector,
        paths=tuple(mode.split("+")),
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
        fusion=fusion,
    )


def _select_scored(questions: list[dict]) -> tuple[list[dict], int]:
    """Keep questions with a non-empty expected list; return (kept, skipped count)."""
    scored = [q for q in questions if q["expected"]]
    return scored, len(questions) - len(scored)


def run_retrieval_eval(
    client: QdrantClient,
    collection: str,
    mode: str,
    top_k: int,
    detector: ExactDetector,
    *,
    lang_source: str = "golden",
    sparse_query_transformer=None,
    query_transformer=None,
    topics: dict | None = None,
    norm_ar: str = "off",
    dense_model: str = "e5-base",
    fusion: str | None = None,
    rerank: str | None = None,
) -> tuple[list[dict], int]:
    from app.rag.query_analyzer import classify_query
    from app.retrieval.language import detect_language

    questions = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
    retriever = build_retriever(
        client, collection, mode, detector,
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
        norm_ar=norm_ar,
        dense_model=dense_model,
        fusion=fusion,
    )
    if rerank:
        retriever = RerankedRetriever(retriever, CrossEncoderReranker(rerank), candidate_k=50)
    scored, skipped = _select_scored(questions)
    rows: list[dict] = []
    for q in scored:
        detected = detect_language(q["question"])
        analysis = classify_query(q["question"], topics) if topics else None
        hits = retriever.search(
            q["question"], lang=routing_lang(q["question"], q["language"], lang_source), top_k=top_k
        )
        rows.append({
            "id": q["id"], "language": q["language"], "detected_lang": detected,
            "intent": analysis.intent if analysis else "", "topic": analysis.topic if analysis else "",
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
    parser = argparse.ArgumentParser(description="Week 4 query-understanding evaluation (§16, §27)")
    parser.add_argument("--mode", choices=MODES, default="dense")
    parser.add_argument("--url", default=os.environ.get("QDRANT_URL", DEFAULT_URL))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--lang-source", choices=LANG_SOURCES, default="golden")
    parser.add_argument("--expansion", choices=EXPANSIONS, default="none")
    parser.add_argument("--ar-translate", choices=AR_TRANSLATE, default="none")
    parser.add_argument(
        "--norm-ar", choices=("off", "light", "full"), default="off",
        help="Arabic query normalization tier: light applies the light tier to the dense "
             "retriever only; full applies the full tier to the BM25 sparse retriever only "
             "(matrix rows pick one tier per run).",
    )
    parser.add_argument(
        "--dense-model", choices=("e5-base", "bge-m3"), default="e5-base",
        help="dense encoder for the dense path: e5-base (768-dim, prefixed) "
             "or bge-m3 (1024-dim, no prefixes)",
    )
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--tag", default="w6")
    parser.add_argument("--fusion", choices=FUSIONS, default=None,
                        help="merge mode when both dense+sparse paths run: rrf "
                             "(default when both paths are active) or interleave (legacy)")
    parser.add_argument(
        "--rerank", nargs="?", const="BAAI/bge-reranker-base", default=None,
        help="opt-in cross-encoder reranker over fetched candidates (slow: downloads the model)",
    )
    args = parser.parse_args(argv)
    if args.expansion == "sparse" and "sparse" not in args.mode:
        parser.error("--expansion sparse requires --mode to include sparse")
    if args.fusion and "sparse" not in args.mode:
        parser.error("--fusion requires --mode to include sparse")
    if args.rerank and args.mode != "dense+sparse":
        parser.error("--rerank requires --mode dense+sparse (rerank over fused candidates)")
    if args.fusion == "interleave" and args.rerank:
        parser.error("--rerank is only sanctioned with --fusion rrf (interleave+rerank is unmeasured)")

    try:
        client = QdrantClient(url=args.url, timeout=5)
    except (ApiException, OSError) as exc:
        print(f"[eval] ERROR: cannot connect to Qdrant at {args.url} ({type(exc).__name__})")
        return 1

    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    sparse_query_transformer = None
    if args.expansion == "sparse":
        from functools import partial

        from app.rag.terminology import expand_query, load_synonyms

        synonyms = load_synonyms(Path(DEFAULT_SYNONYMS))
        sparse_query_transformer = partial(expand_query, synonyms=synonyms)
    query_transformer = None
    if args.ar_translate != "none":
        from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch

        questions_all = json.loads(Path("evaluation/questions.json").read_text(encoding="utf-8"))
        ar_texts = collect_ar_texts(_select_scored(questions_all)[0], args.lang_source)
        try:
            translations = translate_batch(ar_texts, args.ar_translate)
        except TranslationError as exc:
            print(f"[eval] ERROR: {exc}")
            return 1
        cache_path = Path(args.out_dir) / f"{date.today().isoformat()}-{args.tag}-ar-translations-{args.ar_translate}.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {q: {"text": t, "src": "ar", "dest": args.ar_translate} for q, t in translations.items()},
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        print(f"[eval] ar-translations: wrote {len(translations)} entries -> {cache_path}")
        query_transformer = GoogleTranslateTransformer(translations, args.ar_translate)
    from app.rag.query_analyzer import load_topics

    topics = load_topics(Path(DEFAULT_TOPICS))  # classifier columns recorded in every run
    rows, skipped = run_retrieval_eval(
        client, args.collection, args.mode, args.top_k, detector,
        lang_source=args.lang_source,
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
        topics=topics,
        norm_ar=args.norm_ar,
        dense_model=args.dense_model,
        fusion=args.fusion,
        rerank=args.rerank,
    )
    probes = run_probe_eval(client, args.collection, detector)
    agg = aggregate_by_language(rows, top_k=args.top_k)
    tag = date.today().isoformat()
    slug = compose_slug(args.mode, args.lang_source, args.expansion, args.ar_translate, args.norm_ar, args.dense_model, fusion=args.fusion, rerank=args.rerank is not None)
    names = metric_names(args.top_k)

    _write_csv(
        Path(args.out_dir) / f"{tag}-{args.tag}-{slug}-summary.csv",
        ["language", "questions", *names],
        [{"language": lang, **vals} for lang, vals in agg.items()],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-{args.tag}-{slug}-per-question.csv",
        ["id", "language", "detected_lang", "intent", "topic", "retrieved", "expected", *names],
        [
            {"id": r["id"], "language": r["language"], "detected_lang": r["detected_lang"],
             "intent": r["intent"], "topic": r["topic"],
             "retrieved": " ".join(r["retrieved"]), "expected": " ".join(r["expected"]),
             **_score_row(r["retrieved"], r["expected"], r["grades"], args.top_k)}
            for r in rows
        ],
    )
    _write_csv(
        Path(args.out_dir) / f"{tag}-{args.tag}-{slug}-exact-ref.csv",
        ["id", "query", "expected_source_id", "detected", "validated"],
        [{k: p[k] for k in ("id", "query", "expected_source_id", "detected", "validated")}
         for p in probes],
    )

    fusion_info = f" fusion={args.fusion}" if args.fusion else ""
    rerank_info = f" rerank={args.rerank}" if args.rerank else ""
    print(f"[eval] mode={args.mode}{fusion_info}{rerank_info} collection={args.collection} "
          f"questions={len(rows)} skipped_no_answer={skipped} (refusal/out-of-scope -> W7)")
    recall_key, mrr_key, ndcg_key = f"recall@{args.top_k}", f"mrr@{args.top_k}", f"ndcg@{args.top_k}"
    for lang, vals in agg.items():
        print(f"[eval] {lang}: {recall_key}={vals[recall_key]:.3f} {ndcg_key}={vals[ndcg_key]:.3f} "
              f"{mrr_key}={vals[mrr_key]:.3f} questions={vals['questions']}")
    if args.lang_source == "detected":
        for lang, acc in detection_by_language(rows).items():
            print(f"[eval] detection-accuracy {lang}: {acc:.3f}")
    positives = [p["detected"] for p in probes if not p["negative"]]
    print(f"[eval] exact-ref detection-only (positive probes)={exact_reference_accuracy(positives):.3f} "
          f"validated (all probes)={exact_reference_accuracy([p['validated'] for p in probes]):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
