import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.context.classifier import LexiconClassifier
from app.context.pipeline import ConversationPipeline
from app.context.resolver import ContextResolver
from app.context.rewriter import RuleBasedRewriter, normalize_standalone
from app.context.state import JsonConversationStore
from app.indexing.embedding import MultilingualE5Embedder
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG
from app.retrieval.retriever import fetch_by_source_id

RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}
REQUIRED_TURN_FIELDS = (
    "question", "expected_kind", "expected_follow_up",
    "expected_standalone", "expected_evidence_ids", "expected_topic",
)
VALID_KINDS = RETRIEVAL_KINDS | {"evidence_reference"}
METRIC_NAMES = (
    "follow_up_detection_accuracy",
    "standalone_question_correctness",
    "context_switch_accuracy",
    "evidence_reference_resolution_accuracy",
    "recall_at_10_after_resolution",
    "citation_correctness_per_turn",
)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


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


def _validate(convs) -> bool:
    ok = True
    for c in convs:
        for field in ("id", "language", "turns"):
            if field not in c:
                print(f"error: conversation missing field {field!r}", file=sys.stderr)
                ok = False
        if not c.get("turns"):
            print(f"error: {c.get('id')!r} has no turns", file=sys.stderr)
            ok = False
        for i, t in enumerate(c.get("turns", [])):
            for field in REQUIRED_TURN_FIELDS:
                if field not in t:
                    print(f"error: {c.get('id')!r} turn {i} missing {field!r}", file=sys.stderr)
                    ok = False
            if t.get("expected_kind") not in VALID_KINDS:
                print(f"error: {c.get('id')!r} turn {i} bad expected_kind {t.get('expected_kind')!r}", file=sys.stderr)
                ok = False
    return ok


def evaluate_conversation(pipeline, conv, client, collection) -> tuple[dict, list]:
    counts = {name + "_ok": 0 for name in METRIC_NAMES}
    counts.update({name + "_total": 0 for name in METRIC_NAMES})
    rows = []
    for i, t in enumerate(conv["turns"]):
        result = pipeline.ask(conv["id"], t["question"])
        expected = set(t["expected_evidence_ids"])
        counts["follow_up_detection_accuracy_total"] += 1
        counts["follow_up_detection_accuracy_ok"] += int(
            result.detected_follow_up == t["expected_follow_up"]
        )
        if t["expected_standalone"] is not None:
            counts["standalone_question_correctness_total"] += 1
            counts["standalone_question_correctness_ok"] += int(
                normalize_standalone(result.standalone_question or "")
                == normalize_standalone(t["expected_standalone"])
            )
        if t["expected_kind"] in ("context_switch", "standalone"):
            counts["context_switch_accuracy_total"] += 1
            counts["context_switch_accuracy_ok"] += int(
                result.resolution_kind == t["expected_kind"]
            )
        if t["expected_kind"] == "evidence_reference":
            counts["evidence_reference_resolution_accuracy_total"] += 1
            counts["evidence_reference_resolution_accuracy_ok"] += int(
                set(result.resolved_evidence_ids) == expected
            )
        if t["expected_kind"] in RETRIEVAL_KINDS:
            counts["recall_at_10_after_resolution_total"] += 1
            counts["recall_at_10_after_resolution_ok"] += int(
                expected <= {h.source_id for h in result.hits}
            )
        denominator = (
            result.resolved_evidence_ids
            if t["expected_kind"] == "evidence_reference"
            else result.evidence_ids
        )
        counts["citation_correctness_per_turn_total"] += len(denominator)
        turn_citation_ok = 0
        for sid in denominator:
            hit = fetch_by_source_id(client, collection=collection, source_id=sid)
            if hit is not None and hit.source_id == sid:
                turn_citation_ok += 1
                counts["citation_correctness_per_turn_ok"] += 1
        rows.append(
            {
                "conversation_id": conv["id"],
                "turn_index": i,
                "language": conv["language"],
                "question": t["question"],
                "expected_kind": t["expected_kind"],
                "actual_kind": result.resolution_kind,
                "expected_follow_up": t["expected_follow_up"],
                "detected_follow_up": result.detected_follow_up,
                "expected_standalone": t["expected_standalone"] or "",
                "actual_standalone": result.standalone_question or "",
                "expected_evidence_ids": "|".join(t["expected_evidence_ids"]),
                "actual_evidence_ids": "|".join(result.evidence_ids),
                "citation_ok": f"{turn_citation_ok}/{len(denominator)}",
                "elapsed_ms": f"{result.elapsed_ms:.1f}" if result.elapsed_ms else "",
            }
        )
    return counts, rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate multi-turn context resolution.")
    parser.add_argument("--conversations", type=Path, default=PROJECT_ROOT / "evaluation" / "conversations.json")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    parser.add_argument("--conversation-id", default=None, help="run only this conversation")
    parser.add_argument("--top-k", type=int, default=10)
    args = parser.parse_args()

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    collection = qdrant_cfg["collection"]
    convs = _read_json(args.conversations)
    if args.conversation_id:
        convs = [c for c in convs if c["id"] == args.conversation_id]
        if not convs:
            print(f"error: conversation {args.conversation_id!r} not found", file=sys.stderr)
            return 1
    if not _validate(convs):
        return 1

    known_ids = _collect_source_ids(client, collection)
    missing = [
        (c["id"], i, sid)
        for c in convs
        for i, t in enumerate(c["turns"])
        for sid in t["expected_evidence_ids"]
        if sid not in known_ids
    ]
    if missing:
        for cid, i, sid in missing:
            print(f"error: {cid} turn {i}: expected id missing from index: {sid}", file=sys.stderr)
        return 1

    production_key = next(
        k for k, v in MODEL_CATALOG.items() if v.model_id == qdrant_cfg["embedding_model"]
    )
    retriever = HybridRetriever(
        client,
        collection=collection,
        embedder=MultilingualE5Embedder(model_name=qdrant_cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store,
        retriever=retriever,
        classifier=LexiconClassifier(),
        resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(),
    )

    overall = {name + "_ok": 0 for name in METRIC_NAMES}
    overall.update({name + "_total": 0 for name in METRIC_NAMES})
    all_rows = []
    for conv in convs:
        store.delete(conv["id"])
        counts, rows = evaluate_conversation(pipeline, conv, client, collection)
        for name in METRIC_NAMES:
            overall[name + "_ok"] += counts[name + "_ok"]
            overall[name + "_total"] += counts[name + "_total"]
        all_rows.extend(rows)

    print("\nConversation context metrics:")
    print(f"  {'metric':<42} {'score':>8}  {'ok/total':>12}")
    summary = {}
    for name in METRIC_NAMES:
        total = overall[name + "_total"]
        score = overall[name + "_ok"] / total if total else 0.0
        summary[name] = score
        print(f"  {name:<42} {score:>8.3f}  {overall[name + '_ok']:>4}/{total:<4}")

    stamp = date.today().isoformat()
    metrics_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-context-metrics.csv"
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with metrics_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["section", "label", "value"])
        for name in METRIC_NAMES:
            writer.writerow(["metrics", name, f"{summary[name]:.3f}"])
            writer.writerow(["metrics", f"{name} ok/total", f"{overall[name + '_ok']}/{overall[name + '_total']}"])

    turns_path = PROJECT_ROOT / "evaluation" / "results" / f"{stamp}-context-turns.csv"
    turns_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(all_rows[0].keys()) if all_rows else []
    with turns_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)

    report_path = PROJECT_ROOT / "evaluation" / "reports" / f"{stamp}-week5-context-eval.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Multi-Turn Context Evaluation — {stamp}",
        "",
        f"- Conversations: {len(convs)} (turns: {len(all_rows)})",
        f"- Retrieval: hybrid (BM25+RRF), top-k {args.top_k}",
        "",
        "## Summary",
        "",
        "| metric | score | ok/total |",
        "|---|---|---|",
    ]
    for name in METRIC_NAMES:
        lines.append(f"| {name} | {summary[name]:.3f} | {overall[name + '_ok']}/{overall[name + '_total']} |")
    lines += ["", "## Per-turn results", "", "| conv | turn | expected kind | actual kind | follow-up ok | standalone ok | evidence ids |", "|---|---|---|---|---|---|---|"]
    for row in all_rows:
        lines.append(
            f"| {row['conversation_id']} | {row['turn_index']} | {row['expected_kind']} | {row['actual_kind']} "
            f"| {row['expected_follow_up'] == row['detected_follow_up']} "
            f"| {row['expected_standalone'] == row['actual_standalone']} "
            f"| {row['actual_evidence_ids']} |"
        )
    lines.append("")
    report_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"\nmetrics written: {metrics_path}")
    print(f"turns written: {turns_path}")
    print(f"report written: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
