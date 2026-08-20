#!/usr/bin/env python3
import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import uvicorn
from qdrant_client import QdrantClient

from app.api.app import create_app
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

import json


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Islamic RAG HTTP API.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    args = parser.parse_args()

    cfg = json.loads(args.qdrant_config.read_text(encoding="utf-8"))
    url = os.environ.get("QDRANT_URL", cfg["url"])
    client = QdrantClient(url=url, timeout=30)
    client.get_collections()
    collection = cfg["collection"]
    production_key = next(k for k, v in MODEL_CATALOG.items() if v.model_id == cfg["embedding_model"])
    retriever = HybridRetriever(
        client, collection=collection,
        embedder=MultilingualE5Embedder(model_name=cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )
    llm = OpenAICompatibleClient.from_env()
    answerer = AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm))
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store, retriever=retriever,
        classifier=LexiconClassifier(), resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(), answerer=answerer,
    )
    uvicorn.run(create_app(pipeline), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())