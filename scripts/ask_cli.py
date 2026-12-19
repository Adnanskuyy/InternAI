"""Ask the InternAI answer pipeline a one-shot or interactive question.

Mirrors the wiring of ``scripts/evaluate_conversations.py``: config-driven
Qdrant client, the default dense retriever, topics, and a
``ConversationPipeline`` with an ``AnswerPipeline`` answerer. The API key and
model come from the environment (``OPENAI_API_KEY`` / ``RAG_MODEL`` by default);
only the endpoint/model can be overridden by flags.

Usage:
    uv run python -m scripts.ask_cli --question "Apa hukum wudhu menurut Fathul Mu'in?"
    uv run python -m scripts.ask_cli --conversation-id c1
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.answer import AnswerGenerationError
from app.rag.answer_models import AnswerResult
from app.rag.capability import SourceCapabilities
from app.rag.llm import LLMTransportError, OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.query_analyzer import load_topics
from scripts.evaluate_retrieval import build_detector, build_retriever

DEFAULT_URL = "http://localhost:6333"
DEFAULT_COLLECTION = "islamic-sources-v3-kitab"
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_STORE_DIR = "data/conversations"
DEFAULT_TOP_K = 10
DEFAULT_MODE = "dense"
EMPTY = "tidak ada"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ask the InternAI answer pipeline one question or chat interactively."
    )
    parser.add_argument("--question", default=None, help="ask a single question and exit")
    parser.add_argument(
        "--conversation-id",
        default=None,
        help="reuse a conversation id (required for interactive multi-turn)",
    )
    parser.add_argument(
        "--base-url", default=None, help="OpenAI-compatible base URL (default: OPENAI_BASE_URL)"
    )
    parser.add_argument("--model", default=None, help="chat model (default: RAG_MODEL)")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    return parser.parse_args(argv)


def build_answerer(args: argparse.Namespace) -> AnswerPipeline:
    client = OpenAICompatibleClient(base_url=args.base_url, model=args.model)
    capabilities = SourceCapabilities.from_config()
    return AnswerPipeline(client, capabilities)


def build_pipeline(args: argparse.Namespace) -> ConversationPipeline:
    client = QdrantClient(url=DEFAULT_URL, timeout=5)
    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    retriever = build_retriever(client, args.collection, DEFAULT_MODE, detector)
    topics = load_topics(Path(DEFAULT_TOPICS))
    store = JsonConversationStore(Path(DEFAULT_STORE_DIR))
    return ConversationPipeline(
        retriever,
        store,
        topics,
        top_k=args.top_k,
        answerer=build_answerer(args),
    )


def _join(items: list[str]) -> str:
    return "; ".join(items) if items else EMPTY


def render_answer(result: AnswerResult) -> str:
    lines = ["=== JAWABAN ===", f"Ringkasan: {result.answer.summary}"]
    for index, section in enumerate(result.answer.sections, start=1):
        cited = ", ".join(section.evidence_ids) or "tanpa sitasi"
        lines.append(f"{index}. [{cited}] {section.text}")
    if not result.answer.sections:
        lines.append("(tidak ada bagian jawaban; lihat batasan di bawah)")
    lines.append(f"Kesimpulan: {result.answer.conclusion}")
    return "\n".join(lines)


def render_evidences(result: AnswerResult) -> str:
    lines = ["=== DALIL ==="]
    if not result.evidences:
        lines.append(f"({EMPTY})")
    for evidence in result.evidences:
        lines.append(
            f"{evidence.evidence_id} — {evidence.source_name} — {evidence.reference}"
        )
    return "\n".join(lines)


def render_verification(result: AnswerResult) -> str:
    verification = result.verification
    lines = [
        "=== VERIFIKASI ===",
        f"status: {verification.status}",
        f"confidence: {result.confidence}",
        f"citation_violations: {_join(verification.citation_violations)}",
        f"unsupported_claims: {_join(verification.unsupported_claims)}",
        f"limitations: {_join(result.limitations)}",
    ]
    return "\n".join(lines)


def render_turn(turn) -> str:
    if turn.answer is None:
        return "=== JAWABAN ===\n(tidak ada jawaban: answerer tidak aktif)"
    return "\n\n".join(
        [
            render_answer(turn.answer),
            render_evidences(turn.answer),
            render_verification(turn.answer),
        ]
    )


def _run_one_shot(pipeline, conversation_id: str, question: str, out) -> int:
    print(f"[ask] conversation {conversation_id}: {question}", file=out)
    try:
        turn = pipeline.ask(conversation_id, question)
    except (LLMTransportError, AnswerGenerationError) as exc:
        print(f"[ask] ERROR: {exc}", file=out)
        return 1
    print(render_turn(turn), file=out)
    return 0


def _run_interactive(pipeline, conversation_id: str, out, input_stream) -> int:
    print(
        f"[ask] interactive mode — conversation {conversation_id}. "
        "Type 'exit' or submit an empty line to quit.",
        file=out,
    )
    while True:
        try:
            raw = input_stream.readline()
        except KeyboardInterrupt:
            print(file=out)
            return 0
        if raw == "":
            return 0
        question = raw.strip()
        if not question or question.lower() in ("exit", "quit"):
            return 0
        try:
            turn = pipeline.ask(conversation_id, question)
        except (LLMTransportError, AnswerGenerationError) as exc:
            print(f"[ask] ERROR: {exc}", file=out)
            return 1
        print(render_turn(turn), file=out)
        print(file=out)


def main(
    argv: list[str] | None = None,
    *,
    pipeline_factory=None,
    output=None,
    input_stream=None,
) -> int:
    args = parse_args(argv)
    out = output if output is not None else sys.stdout
    if args.question is None and args.conversation_id is None:
        print(
            "[ask] ERROR: provide --question \"...\" for one-shot or "
            "--conversation-id <id> for interactive mode",
            file=out,
        )
        return 2
    conversation_id = args.conversation_id
    if conversation_id is None:
        conversation_id = f"cli-oneshot-{uuid.uuid4().hex[:8]}"
    factory = pipeline_factory or build_pipeline
    try:
        pipeline = factory(args)
    except (ApiException, OSError, FileNotFoundError) as exc:
        print(f"[ask] ERROR: cannot build pipeline: {exc}", file=out)
        return 1
    if args.question is not None:
        return _run_one_shot(pipeline, conversation_id, args.question, out)
    return _run_interactive(
        pipeline,
        conversation_id,
        out,
        input_stream if input_stream is not None else sys.stdin,
    )


if __name__ == "__main__":
    sys.exit(main())
