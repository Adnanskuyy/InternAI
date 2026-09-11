"""Replay the golden conversation set through the context pipeline and report §28 metrics."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from functools import partial
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.query_analyzer import load_topics
from app.rag.terminology import expand_query, load_synonyms
from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch
from evaluation.context_metrics import evidence_reference_matches, standalone_matches
from scripts.evaluate_retrieval import _write_csv, build_detector, build_retriever

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v3-kitab"
DEFAULT_CONVERSATIONS = "evaluation/conversations.json"
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_SYNONYMS = "config/synonyms.json"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_OUT_DIR = "evaluation/results/v2/week5-context"
DEFAULT_STORE_DIR = "data/conversations"
DEFAULT_TOP_K = 10

_REQUIRED_TURN_KEYS = {
    "question",
    "expected_kind",
    "expected_follow_up",
    "expected_standalone",
    "expected_reference_type",
    "expected_evidence_ids",
    "expected_topic",
}
_VALID_KINDS = {"first_turn", "anaphoric", "evidence_reference", "context_switch", "standalone"}
_VALID_REFERENCE_TYPES = {"hadis", "ayat", "generic"}

_PER_TURN_FIELDS = [
    "conversation_id",
    "language",
    "turn_index",
    "question",
    "expected_kind",
    "actual_kind",
    "expected_follow_up",
    "detected_follow_up",
    "expected_standalone",
    "actual_standalone",
    "expected_reference_type",
    "actual_reference_type",
    "expected_evidence_ids",
    "resolved_evidence_ids",
    "evidence_ids",
    "last_evidence_ids",
    "previous_last_evidence_ids",
    "raw_question_recall",
]


def _validate(conversations: list[dict]) -> list[str]:
    errors: list[str] = []
    if not conversations:
        return ["no conversations"]
    for conv in conversations:
        cid = conv.get("id")
        if not isinstance(cid, str) or not cid:
            errors.append("conversation without a string id")
            continue
        if conv.get("language") not in ("id", "en", "ar"):
            errors.append(f"{cid}: language must be id/en/ar")
        turns = conv.get("turns")
        if not isinstance(turns, list) or not turns:
            errors.append(f"{cid}: turns must be a non-empty list")
            continue
        for index, turn in enumerate(turns, start=1):
            prefix = f"{cid} turn {index}"
            missing = _REQUIRED_TURN_KEYS - set(turn)
            if missing:
                errors.append(f"{prefix}: missing {sorted(missing)}")
                continue
            kind = turn["expected_kind"]
            if kind not in _VALID_KINDS:
                errors.append(f"{prefix}: invalid kind {kind!r}")
            if not isinstance(turn["expected_follow_up"], bool):
                errors.append(f"{prefix}: expected_follow_up must be bool")
            if kind == "evidence_reference":
                if turn["expected_reference_type"] not in _VALID_REFERENCE_TYPES:
                    errors.append(
                        f"{prefix}: bad reference type {turn['expected_reference_type']!r}"
                    )
                if turn["expected_standalone"] is not None:
                    errors.append(f"{prefix}: evidence reference must have null standalone")
            elif turn["expected_reference_type"] is not None:
                errors.append(f"{prefix}: reference type only valid on evidence_reference")
            if kind == "anaphoric" and not turn["expected_standalone"]:
                errors.append(f"{prefix}: anaphoric turn needs expected_standalone")
            if kind != "anaphoric" and turn["expected_standalone"] is not None:
                errors.append(f"{prefix}: only anaphoric turns carry expected_standalone")
            ids = turn["expected_evidence_ids"]
            if not isinstance(ids, list) or not all(isinstance(s, str) for s in ids):
                errors.append(f"{prefix}: expected_evidence_ids must be a list of strings")
    return errors


def _slug(mode: str, ar_translate: str, norm_ar: str, dense_model: str) -> str:
    parts = [mode.replace("+", "-")]
    if ar_translate != "none":
        parts.append(f"ar-{ar_translate}")
    if norm_ar != "off":
        parts.append(f"norm{norm_ar}")
    if dense_model != "e5-base":
        parts.append("bge3")
    return "-".join(parts)


def _collect_expected_ids(conversations: list[dict]) -> set[str]:
    return {
        source_id
        for conv in conversations
        for turn in conv["turns"]
        for source_id in turn["expected_evidence_ids"]
    }


def _collect_ar_texts(conversations: list[dict]) -> list[str]:
    texts: list[str] = []
    for conv in conversations:
        if conv["language"] != "ar":
            continue
        for turn in conv["turns"]:
            for text in (turn["question"], turn["expected_standalone"]):
                if text and text not in texts:
                    texts.append(text)
    return texts


def _collect_collection_ids(client: QdrantClient, collection: str) -> set[str]:
    known: set[str] = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection, limit=1000, offset=offset, with_payload=["source_id"], with_vectors=False
        )
        known.update(point.payload["source_id"] for point in points if point.payload)
        if offset is None:
            return known


def run_conversation_eval(
    retriever,
    store: JsonConversationStore,
    topics: dict[str, dict],
    conversations: list[dict],
    *,
    top_k: int = DEFAULT_TOP_K,
    conversation_id: str | None = None,
) -> list[dict]:
    rows: list[dict] = []
    for conv in conversations:
        if conversation_id and conv["id"] != conversation_id:
            continue
        store.delete(conv["id"])
        pipeline = ConversationPipeline(retriever, store, topics, top_k=top_k)
        for turn_index, turn in enumerate(conv["turns"], start=1):
            result = pipeline.ask(conv["id"], turn["question"], lang=conv["language"])
            raw_recall = None
            if result.resolution_kind == "anaphoric":
                raw_hits = retriever.search(turn["question"], top_k=top_k)
                raw_recall = set(turn["expected_evidence_ids"]) <= {h.source_id for h in raw_hits}
            rows.append(
                {
                    "conversation_id": conv["id"],
                    "language": conv["language"],
                    "turn_index": turn_index,
                    "question": turn["question"],
                    "expected_kind": turn["expected_kind"],
                    "actual_kind": result.resolution_kind,
                    "expected_follow_up": turn["expected_follow_up"],
                    "detected_follow_up": result.detected_follow_up,
                    "expected_standalone": turn["expected_standalone"],
                    "actual_standalone": result.standalone_question,
                    "expected_reference_type": turn["expected_reference_type"],
                    "actual_reference_type": result.reference_type,
                    "expected_evidence_ids": turn["expected_evidence_ids"],
                    "resolved_evidence_ids": result.resolved_evidence_ids,
                    "evidence_ids": result.evidence_ids,
                    "last_evidence_ids": result.last_evidence_ids,
                    "previous_last_evidence_ids": rows[-1]["last_evidence_ids"] if rows and rows[-1]["conversation_id"] == conv["id"] else [],
                    "raw_question_recall": raw_recall,
                    "elapsed_ms": result.elapsed_ms,
                }
            )
    return rows


def _rate(flags: list[bool]) -> tuple[int, int]:
    return sum(1 for flag in flags if flag), len(flags)


def compute_metrics(rows: list[dict], retriever) -> dict[str, tuple[int, int]]:
    follow_up = [row["detected_follow_up"] == row["expected_follow_up"] for row in rows]
    standalone = [
        standalone_matches(row["actual_standalone"], row["expected_standalone"])
        for row in rows
        if row["expected_standalone"]
    ]
    context_switch = [
        row["actual_kind"] == row["expected_kind"]
        for row in rows
        if row["expected_kind"] in ("context_switch", "standalone")
    ]
    reference = [
        row["actual_reference_type"] == row["expected_reference_type"]
        and evidence_reference_matches(
            row["resolved_evidence_ids"],
            row["expected_reference_type"],
            row["previous_last_evidence_ids"],
        )
        for row in rows
        if row["expected_kind"] == "evidence_reference"
    ]
    recall = [
        set(row["expected_evidence_ids"]) <= set(row["evidence_ids"])
        for row in rows
        if row["expected_kind"] != "evidence_reference"
    ]
    citation: list[bool] = []
    for row in rows:
        ids = (
            row["resolved_evidence_ids"]
            if row["expected_kind"] == "evidence_reference"
            else row["evidence_ids"]
        )
        for source_id in ids:
            hit = retriever.fetch_by_source_id(source_id)
            citation.append(hit is not None and hit.payload.get("source_id") == source_id)
    return {
        "follow_up_detection_accuracy": _rate(follow_up),
        "standalone_question_correctness": _rate(standalone),
        "context_switch_accuracy": _rate(context_switch),
        "evidence_reference_resolution_accuracy": _rate(reference),
        "recall_at_10_after_resolution": _rate(recall),
        "citation_correctness_per_turn": _rate(citation),
    }


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, list):
        return ";".join(str(item) for item in value)
    return value


def _summary_rows(metrics: dict[str, tuple[int, int]], config: dict[str, object]) -> list[dict]:
    rows = [
        {"metric": f"config.{key}", "ok": "", "total": "", "rate": value}
        for key, value in config.items()
    ]
    for name, (ok, total) in metrics.items():
        rows.append(
            {"metric": name, "ok": ok, "total": total, "rate": f"{ok / total:.3f}" if total else ""}
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("dense", "sparse", "dense+sparse"), default="dense")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--expansion", choices=("none", "sparse"), default="none")
    parser.add_argument("--ar-translate", choices=("none", "id", "en"), default="none")
    parser.add_argument("--norm-ar", choices=("off", "light", "full"), default="off")
    parser.add_argument("--dense-model", choices=("e5-base", "bge-m3"), default="e5-base")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--store-dir", default=DEFAULT_STORE_DIR)
    parser.add_argument("--conversations", default=DEFAULT_CONVERSATIONS)
    parser.add_argument("--topics", default=DEFAULT_TOPICS)
    parser.add_argument("--synonyms", default=DEFAULT_SYNONYMS)
    parser.add_argument("--conversation-id", default=None)
    parser.add_argument("--tag", default="w5")
    args = parser.parse_args(argv)

    if args.expansion == "sparse" and "sparse" not in args.mode:
        print("[eval] ERROR: --expansion sparse requires a sparse path in --mode")
        return 1

    conversations = json.loads(Path(args.conversations).read_text(encoding="utf-8"))
    errors = _validate(conversations)
    if errors:
        for error in errors:
            print(f"[eval] ERROR: {error}")
        return 1

    try:
        client = QdrantClient(url=args.url, timeout=5)
        known = _collect_collection_ids(client, args.collection)
    except (ApiException, OSError) as exc:
        print(f"[eval] ERROR: cannot use Qdrant collection {args.collection!r}: {exc}")
        return 1
    missing = _collect_expected_ids(conversations) - known
    if missing:
        print(
            f"[eval] ERROR: {len(missing)} expected ids missing from {args.collection}: "
            f"{sorted(missing)[:10]}"
        )
        return 1

    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)

    sparse_query_transformer = None
    if args.expansion == "sparse":
        sparse_query_transformer = partial(
            expand_query, synonyms=load_synonyms(Path(args.synonyms))
        )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    query_transformer = None
    if args.ar_translate != "none":
        ar_texts = _collect_ar_texts(conversations)
        try:
            translations = translate_batch(ar_texts, args.ar_translate)
        except TranslationError as exc:
            print(f"[eval] ERROR: translation failed: {exc}")
            return 1
        cache_path = (
            out_dir
            / f"{date.today().isoformat()}-{args.tag}-ar-translations-{args.ar_translate}.json"
        )
        cache_path.write_text(
            json.dumps(
                {
                    text: {"text": translated, "src": "ar", "dest": args.ar_translate}
                    for text, translated in translations.items()
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        query_transformer = GoogleTranslateTransformer(translations, args.ar_translate)

    retriever = build_retriever(
        client,
        args.collection,
        args.mode,
        detector,
        sparse_query_transformer=sparse_query_transformer,
        query_transformer=query_transformer,
        norm_ar=args.norm_ar,
        dense_model=args.dense_model,
    )
    topics = load_topics(Path(args.topics))
    store = JsonConversationStore(Path(args.store_dir))
    rows = run_conversation_eval(
        retriever, store, topics, conversations, top_k=args.top_k, conversation_id=args.conversation_id
    )
    metrics = compute_metrics(rows, retriever)

    slug = _slug(args.mode, args.ar_translate, args.norm_ar, args.dense_model)
    stamp = date.today().isoformat()
    summary_path = out_dir / f"{stamp}-{args.tag}-{slug}-summary.csv"
    per_turn_path = out_dir / f"{stamp}-{args.tag}-{slug}-per-turn.csv"
    _write_csv(
        summary_path,
        ["metric", "ok", "total", "rate"],
        _summary_rows(
            metrics,
            {
                "collection": args.collection,
                "mode": args.mode,
                "expansion": args.expansion,
                "ar_translate": args.ar_translate,
                "norm_ar": args.norm_ar,
                "dense_model": args.dense_model,
                "top_k": args.top_k,
            },
        ),
    )
    _write_csv(
        per_turn_path,
        [*_PER_TURN_FIELDS, "elapsed_ms"],
        [{key: _cell(value) for key, value in row.items()} for row in rows],
    )
    print(f"[eval] wrote {summary_path}")
    print(f"[eval] wrote {per_turn_path}")
    for name, (ok, total) in metrics.items():
        rate = f"{ok / total:.3f}" if total else "n/a"
        print(f"[eval] {name}: {ok}/{total} = {rate}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
