#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.context.classifier import LexiconClassifier
from app.context.pipeline import ConversationPipeline
from app.context.resolver import ContextResolver
from app.context.rewriter import RuleBasedRewriter
from app.context.state import JsonConversationStore
from app.indexing.embedding import MultilingualE5Embedder
from app.rag.answer import OpenAICompatibleGenerator
from app.rag.llm import OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _print_result(result, *, verbose: bool = False) -> None:
    out = [f"Q: {result.question}"]
    if result.answer.summary:
        out.append(f"Ringkasan: {result.answer.summary}")
    for i, section in enumerate(result.answer.sections, start=1):
        out.append(f"\n[{i}] {section.text}")
        out.append(f"    Evidence: {', '.join(section.evidence_ids)}")
    if result.answer.conclusion:
        out.append(f"\nKesimpulan: {result.answer.conclusion}")
    out.append(f"\nConfidence: {result.confidence}")
    if result.limitations:
        out.append("Limitations:")
        out.extend(f"  - {lim}" for lim in result.limitations)
    out.append(f"Verification: {result.verification.status}")
    if result.verification.citation_violations:
        out.extend("  " + v for v in result.verification.citation_violations)
    if result.verification.unsupported_claims:
        out.extend("  " + c for c in result.verification.unsupported_claims)
    if verbose:
        out.append("\nEvidence:")
        for e in result.evidences:
            indo = (e.indonesian or "")[:120]
            out.append(f"  {e.evidence_id} {e.source_id} {e.reference} - {indo}")
    print("\n".join(out))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ask the Islamic RAG pipeline and get a verified structured answer."
    )
    parser.add_argument("--question", default=None, help="single question to answer")
    parser.add_argument("--conversation-id", default=None, help="conversation id (persists state)")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible base URL (default: $OPENAI_BASE_URL)")
    parser.add_argument("--model", default=None, help="model name (default: $RAG_MODEL)")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    collection = qdrant_cfg["collection"]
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

    try:
        llm_client = OpenAICompatibleClient.from_env(base_url=args.base_url, model=args.model)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    answerer = AnswerPipeline(OpenAICompatibleGenerator(llm_client), ClaimVerifier(llm_client))
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store,
        retriever=retriever,
        classifier=LexiconClassifier(),
        resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(),
        answerer=answerer,
    )

    conversation_id = args.conversation_id or "ask-cli"
    if args.question:
        _print_result(pipeline.ask(conversation_id, args.question).answer, verbose=args.verbose)
        return 0

    print("Interactive mode (Ctrl-D to exit).")
    try:
        while True:
            question = input("> ")
            _print_result(pipeline.ask(conversation_id, question).answer, verbose=args.verbose)
            print()
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())