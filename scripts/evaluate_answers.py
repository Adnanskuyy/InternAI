"""Answer-quality evaluation over the golden set (§28 / W8 §5.4).

Replays ``evaluation/questions.json`` through the full answer pipeline (one
conversation per row) and writes per-question + summary CSVs plus gate
verdicts. Wiring mirrors ``scripts/ask_cli.py``: config-driven Qdrant client,
the default dense retriever, topics, ``JsonConversationStore`` and an
``AnswerPipeline`` answerer over an OpenAI-compatible endpoint.

Outputs (``--out-dir``, default ``evaluation/results/v2/week8``), where the
slug is ``<mode>-<model>``:

- ``<slug>-answers.csv`` — one row per question, written after every row so a
  killed hours-long run stays resumable (``--resume``).
- ``<slug>-summary.csv`` — one row per metric (name, score, ok, total) from
  ``app.evaluation.answer_metrics`` plus ``manifest.*`` rows (model,
  collection, mode, top_k, subset flags, timestamp).

Local inference costs minutes per call, so ``--skip-claim-verify`` halves the
LLM calls: the stub returns ``("uncertain", [])``, which the pipeline records
as ``status=passed``/``confidence=medium`` — claim support is therefore
inflated by design and every such row is tagged ``claim_verification=skipped``.

With ``--resume`` the summary covers the rows scored in the current run (earlier
AnswerResults cannot be re-scored from CSV); the manifest records the subset.

Usage:
    uv run python -m scripts.evaluate_answers --ids "Q01,Q27" --out-dir evaluation/results/v2/week8
    uv run python -m scripts.evaluate_answers --limit 5 --skip-claim-verify
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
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
from app.evaluation.answer_metrics import (
    MetricResult,
    citation_correctness,
    claim_support_rate,
    is_refusal,
    recall_at_10,
    refusal_correctness,
)
from app.rag.answer import AnswerGenerationError
from app.rag.capability import SourceCapabilities
from app.rag.llm import LLMTransportError, OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.query_analyzer import load_topics
from scripts.evaluate_retrieval import build_detector, build_retriever

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v3-kitab"
DEFAULT_QUESTIONS = "evaluation/questions.json"
DEFAULT_OUT_DIR = "evaluation/results/v2/week8"
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_TOP_K = 10
DEFAULT_MODE = "dense"

ANSWER_FIELDS = [
    "id",
    "language",
    "question",
    "expected_refusal",
    "actual_refusal",
    "sections_count",
    "citation_violation_count",
    "verification_status",
    "confidence",
    "claim_verification",
    "expected_count",
    "top10_hit_count",
    "recall_hit",
    "elapsed_ms",
    "error",
]

SUMMARY_FIELDS = ["name", "score", "ok", "total"]

METRIC_ORDER = (
    "citation_correctness",
    "claim_support_rate",
    "refusal_correctness",
    "recall_at_10",
)

# D6: COMMITTED gates — set from the measured 41-row baseline on
# deepseek-v4.1-flash via opencode-go (2026-12-18, report
# docs/superpowers/reports/2026-12-13-v2-week8-api-evaluation-report.md).
# Measured: citation 1.000, claim_support 0.786, refusal_correctness 0.707,
# recall_at_10 0.132. The refusal floor is the answer layer's committed
# level: the §26/§22 refusal MECHANISM scored 100% (Q27 exact); the 12
# misses decompose into 10 retrieval-driven rows (8 ar with zero retrieval —
# retrieval — the standing W6 finding — plus Q09/Q19 with thin retrieval) and
# the 2 out-of-corpus rows Q29/Q30 (kept as-authored per user decision
# 2026-12-18 — permanent documented misses, see the report).
# recall_at_10 uses the strict all-or-nothing subset definition — the
# authoritative retrieval guardrail stays the W5/W6 graded nDCG harness.
COMMITTED = {
    "citation_correctness": 0.95,
    "claim_support_rate": 0.75,
    "refusal_correctness": 0.70,
    "recall_at_10": 0.10,
}

SKIPPED_CLAIM_VERIFICATION = "skipped"
CHECKED_CLAIM_VERIFICATION = "checked"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the answer-quality evaluation (§28) over the golden question set."
    )
    parser.add_argument(
        "--ids",
        default=None,
        help='comma-separated question ids, e.g. "Q01,Q27" (default: all rows)',
    )
    parser.add_argument("--limit", type=int, default=None, help="take the first N rows in file order")
    parser.add_argument(
        "--languages", default=None, help='comma-separated languages, e.g. "id,en" (default: all)'
    )
    parser.add_argument(
        "--skip-claim-verify",
        action="store_true",
        help="stub the claim verifier (verdict 'uncertain') to halve the LLM calls",
    )
    parser.add_argument("--no-gate", action="store_true", help="skip gate checks and error-count exit")
    parser.add_argument(
        "--resume", action="store_true", help="skip ids already answered without an error in out-dir"
    )
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--store-dir", default=None, help="conversation store dir (default: temp dir)")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--mode", choices=("dense", "sparse", "dense+sparse"), default=DEFAULT_MODE)
    parser.add_argument(
        "--base-url", default=None, help="OpenAI-compatible base URL (default: OPENAI_BASE_URL)"
    )
    parser.add_argument("--model", default=None, help="chat model (default: RAG_MODEL)")
    parser.add_argument("--questions", default=DEFAULT_QUESTIONS)
    return parser.parse_args(argv)


def _split_flags(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def select_rows(
    questions: list[dict],
    *,
    ids: str | None = None,
    limit: int | None = None,
    languages: str | None = None,
) -> list[dict]:
    """Subset the golden rows by id/language, then take the first N in file order."""
    rows = [row for row in questions if row.get("id")]
    wanted = {qid.upper() for qid in _split_flags(ids)}
    if wanted:
        rows = [row for row in rows if str(row["id"]).upper() in wanted]
    langs = {lang.lower() for lang in _split_flags(languages)}
    if langs:
        rows = [row for row in rows if str(row.get("language", "")).lower() in langs]
    if limit is not None:
        rows = rows[: max(limit, 0)]
    return rows


class SkippedClaimVerifier:
    """``--skip-claim-verify`` stub (§5.4): no verification call, ever.

    Returns the frozen ``("uncertain", [])`` verdict, so ``AnswerPipeline``
    records ``status=passed`` with ``confidence=medium`` — the cheap mode halves
    the LLM calls per row and therefore inflates claim support by design; rows
    are tagged ``claim_verification=skipped`` so the CSV says so.
    """

    def verify(self, question, evidences, answer) -> tuple[str, list[str]]:
        return "uncertain", []


def build_answerer(args: argparse.Namespace, *, answerer_factory=None) -> AnswerPipeline:
    if answerer_factory is not None:
        return answerer_factory(args)
    client = OpenAICompatibleClient(base_url=args.base_url, model=args.model)
    verifier = SkippedClaimVerifier() if args.skip_claim_verify else None
    return AnswerPipeline(client, SourceCapabilities.from_config(), verifier=verifier)


def build_pipeline(args: argparse.Namespace, *, answerer_factory=None) -> ConversationPipeline:
    client = QdrantClient(url=DEFAULT_URL, timeout=5)
    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    retriever = build_retriever(client, args.collection, args.mode, detector)
    topics = load_topics(Path(DEFAULT_TOPICS))
    store = JsonConversationStore(Path(args.store_dir_resolved))
    return ConversationPipeline(
        retriever,
        store,
        topics,
        top_k=args.top_k,
        answerer=build_answerer(args, answerer_factory=answerer_factory),
    )


def _model_label(args: argparse.Namespace) -> str:
    return args.model or os.environ.get("RAG_MODEL") or "(default)"


def _slug(mode: str, model: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-").lower() or "default"
    return f"{mode.replace('+', '-')}-{safe}"


def answers_path(out_dir: str | Path, slug: str) -> Path:
    return Path(out_dir) / f"{slug}-answers.csv"


def summary_path(out_dir: str | Path, slug: str) -> Path:
    return Path(out_dir) / f"{slug}-summary.csv"


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return value


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _top10_source_ids(turn) -> set[str]:
    return {hit.source_id for hit in list(getattr(turn, "hits", None) or [])[:10]}


def _answer_row(question_row: dict, turn, claim_verification: str) -> dict:
    answer = turn.answer
    expected = set(question_row.get("expected") or [])
    top10 = _top10_source_ids(turn)
    return {
        "id": question_row["id"],
        "language": question_row.get("language", ""),
        "question": question_row["question"],
        "expected_refusal": bool(question_row.get("expected_refusal")),
        "actual_refusal": is_refusal(answer),
        "sections_count": len(answer.answer.sections),
        "citation_violation_count": len(answer.verification.citation_violations),
        "verification_status": answer.verification.status,
        "confidence": answer.confidence,
        "claim_verification": claim_verification,
        "expected_count": len(expected),
        "top10_hit_count": len(expected & top10),
        "recall_hit": (expected <= top10) if expected else None,
        "elapsed_ms": round(float(getattr(turn, "elapsed_ms", 0.0)), 1),
        "error": "",
    }


def _error_row(question_row: dict, message: str, claim_verification: str) -> dict:
    return {
        "id": question_row["id"],
        "language": question_row.get("language", ""),
        "question": question_row["question"],
        "expected_refusal": bool(question_row.get("expected_refusal")),
        "actual_refusal": None,
        "sections_count": None,
        "citation_violation_count": None,
        "verification_status": None,
        "confidence": None,
        "claim_verification": claim_verification,
        "expected_count": len(set(question_row.get("expected") or [])),
        "top10_hit_count": None,
        "recall_hit": None,
        "elapsed_ms": None,
        "error": message,
    }


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _compute_metrics(scored: list[dict]) -> dict[str, MetricResult]:
    results = [item["answer"] for item in scored]
    return {
        "citation_correctness": citation_correctness(results),
        "claim_support_rate": claim_support_rate(results),
        "refusal_correctness": refusal_correctness(
            results, [item["expected_refusal"] for item in scored]
        ),
        "recall_at_10": recall_at_10(
            [item["turn"] for item in scored], [item["expected"] for item in scored]
        ),
    }


def _summary_rows(
    metrics: dict[str, MetricResult], args: argparse.Namespace, answered_rows: int
) -> list[dict]:
    rows = [
        {
            "name": name,
            "score": f"{metrics[name].score:.3f}",
            "ok": metrics[name].ok,
            "total": metrics[name].total,
        }
        for name in METRIC_ORDER
    ]
    manifest = [
        ("model", _model_label(args)),
        ("collection", args.collection),
        ("mode", args.mode),
        ("top_k", args.top_k),
        ("ids", args.ids),
        ("limit", args.limit),
        ("languages", args.languages),
        ("skip_claim_verify", args.skip_claim_verify),
        ("questions", args.questions),
        ("rows", answered_rows),
        ("timestamp", _timestamp()),
    ]
    rows.extend(
        {"name": f"manifest.{key}", "score": _cell(value), "ok": "", "total": ""}
        for key, value in manifest
    )
    return rows


def _read_csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _apply_resume(path: Path, rows: list[dict], out) -> tuple[list[dict], list[dict]]:
    """Keep completed rows from the existing CSV; re-run errored/missing ids."""
    if not path.exists():
        return [], rows
    existing = _read_csv_rows(path)
    completed = {row.get("id") for row in existing if not row.get("error")}
    keep = [row for row in existing if row.get("id") in completed]
    pending = [row for row in rows if row["id"] not in completed]
    skipped = len(rows) - len(pending)
    if skipped:
        print(f"[eval] resume: skipping {skipped} completed id(s)", file=out)
    if keep:
        print(
            f"[eval] resume: metrics cover the {len(pending)} row(s) scored in this run; "
            "the answers CSV keeps the earlier rows",
            file=out,
        )
    return keep, pending


def _evaluate_gates(
    metrics: dict[str, MetricResult], thresholds: dict[str, float] | None = None
) -> list[tuple[str, float, float, bool]]:
    """Compare each metric score against its gate; returns (name, score, threshold, passed)."""
    limits = COMMITTED if thresholds is None else thresholds
    verdicts: list[tuple[str, float, float, bool]] = []
    for name in METRIC_ORDER:
        threshold = limits[name]
        score = metrics[name].score
        verdicts.append((name, score, threshold, score >= threshold))
    return verdicts


def main(
    argv: list[str] | None = None,
    *,
    pipeline_factory=None,
    answerer_factory=None,
    output=None,
) -> int:
    args = parse_args(argv)
    out = output if output is not None else sys.stdout

    questions = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    rows = select_rows(questions, ids=args.ids, limit=args.limit, languages=args.languages)
    if not rows:
        print("[eval] ERROR: no questions matched the subset filters", file=out)
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    store_dir = (
        Path(args.store_dir)
        if args.store_dir
        else Path(tempfile.mkdtemp(prefix="eval-answers-"))
    )
    args.store_dir_resolved = str(store_dir)
    claim_verification = (
        SKIPPED_CLAIM_VERIFICATION if args.skip_claim_verify else CHECKED_CLAIM_VERIFICATION
    )
    slug = _slug(args.mode, _model_label(args))

    existing_rows: list[dict] = []
    if args.resume:
        existing_rows, rows = _apply_resume(answers_path(out_dir, slug), rows, out)
        if not rows:
            print("[eval] resume: nothing left to run", file=out)
            return 0

    factory = pipeline_factory or partial(build_pipeline, answerer_factory=answerer_factory)
    try:
        pipeline = factory(args)
    except (ApiException, OSError, FileNotFoundError) as exc:
        print(f"[eval] ERROR: cannot build pipeline: {exc}", file=out)
        return 1

    answer_rows: list[dict] = list(existing_rows)
    answers_csv = answers_path(out_dir, slug)

    def flush() -> None:
        # ≤41 rows: rewriting per row keeps a killed hours-long run resumable.
        _write_csv(
            answers_csv,
            ANSWER_FIELDS,
            [{key: _cell(value) for key, value in row.items()} for row in answer_rows],
        )

    scored: list[dict] = []
    for question_row in rows:
        conversation_id = f"eval-{question_row['id']}"
        try:
            turn = pipeline.ask(
                conversation_id, question_row["question"], lang=question_row.get("language")
            )
        except Exception as exc:  # hours-long runs must survive one bad row
            if isinstance(exc, (LLMTransportError, AnswerGenerationError)):
                message = str(exc)
            else:
                message = f"{type(exc).__name__}: {exc}"
            answer_rows.append(_error_row(question_row, message, claim_verification))
            print(f"[eval] {question_row['id']} ERROR: {message}", file=out)
            flush()
            continue
        if turn.answer is None:
            message = "no answer produced (answerer inactive)"
            answer_rows.append(_error_row(question_row, message, claim_verification))
            print(f"[eval] {question_row['id']} ERROR: {message}", file=out)
            flush()
            continue
        answer_rows.append(_answer_row(question_row, turn, claim_verification))
        scored.append(
            {
                "answer": turn.answer,
                "turn": turn,
                "expected": set(question_row.get("expected") or []),
                "expected_refusal": bool(question_row.get("expected_refusal")),
            }
        )
        print(f"[eval] {question_row['id']} answered ({turn.elapsed_ms:.0f} ms)", file=out)
        flush()

    print(f"[eval] wrote {answers_csv}", file=out)

    metrics = _compute_metrics(scored)
    _write_csv(
        summary_path(out_dir, slug),
        SUMMARY_FIELDS,
        _summary_rows(metrics, args, len(answer_rows)),
    )
    print(f"[eval] wrote {summary_path(out_dir, slug)}", file=out)
    if args.no_gate:
        print("[gate] skipped (--no-gate)", file=out)
        return 0
    gate_failures = 0
    for name, score, threshold, passed in _evaluate_gates(metrics):
        if not metrics[name].total:
            # Nothing was observed for this metric (e.g. a refusal-only slice):
            # an absent measurement is not a breach.
            print(f"[gate] SKIP {name}: no rows scored", file=out)
            continue
        print(
            f"[gate] {'PASS' if passed else 'FAIL'} {name}: "
            f"{score:.3f} {'>=' if passed else '<'} {threshold:.2f}",
            file=out,
        )
        if not passed:
            gate_failures += 1
    errors = sum(1 for row in answer_rows if row["error"])
    if errors:
        print(f"[eval] {errors} of {len(answer_rows)} rows errored", file=out)
        return 1
    return 1 if gate_failures else 0


if __name__ == "__main__":
    sys.exit(main())
