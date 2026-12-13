"""Serve the InternAI pipeline over HTTP (v2 Week 8, spec §5.5).

Wiring is cloned from ``scripts/ask_cli.py``: registry-driven Qdrant client, the
default dense retriever, topics, ``JsonConversationStore`` and a
``ConversationPipeline`` with an ``AnswerPipeline`` answerer. The difference is
the last step: instead of printing a turn, the pipeline is handed to
``app.api.create_app`` and served by uvicorn.

Environment contract
--------------------
``OPENAI_API_KEY``  API key for the OpenAI-compatible client (any non-empty
                    value for local ollama).
``OPENAI_BASE_URL`` Chat endpoint. Default is the OpenAI cloud API; the
                    model-of-record is the local ollama container, so set
                    ``OPENAI_BASE_URL=http://localhost:11434/v1``.
``RAG_MODEL``       Chat model. Model-of-record:
                    ``RAG_MODEL=qwen3.5:4b`` (local ollama, spec D5).
``QDRANT_URL``      Qdrant endpoint, default ``http://localhost:6333``.

Model-of-record (local ollama)::

    OPENAI_API_KEY=ollama OPENAI_BASE_URL=http://localhost:11434/v1 \\
    RAG_MODEL=qwen3.5:4b uv run python scripts/run_api.py

``QDRANT_URL`` is the one deliberate deviation from ``ask_cli.py``'s hardcoded
URL: docker compose runs the api container beside the ``qdrant`` service, so
compose sets ``QDRANT_URL=http://qdrant:6333`` (see ``docker-compose.yml``).
A hardcoded localhost would make the container unreachable-by-design; the
localhost default is kept for host-side ``uv run``.

Usage:
    uv run python scripts/run_api.py --port 8000
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException

from app.adapters.registry import load_registry
from app.api.app import create_app
from app.context.pipeline import ConversationPipeline
from app.context.state import JsonConversationStore
from app.rag.capability import SourceCapabilities
from app.rag.llm import OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.query_analyzer import load_topics
from scripts.evaluate_retrieval import build_detector, build_retriever

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8000
DEFAULT_TOP_K = 10
DEFAULT_COLLECTION = "islamic-sources-v3-kitab"
DEFAULT_MODE = "dense"
DEFAULT_TOPICS = "config/topics.json"
DEFAULT_CONFIG = "config/sources.json"
DEFAULT_SOURCE_ROOT = "source_truth"
DEFAULT_STORE_DIR = "data/conversations"
DEFAULT_QDRANT_URL = "http://localhost:6333"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the InternAI Islamic RAG API.")
    parser.add_argument("--host", default=DEFAULT_HOST, help="bind address")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="bind port")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument(
        "--base-url", default=None, help="OpenAI-compatible base URL (default: OPENAI_BASE_URL)"
    )
    parser.add_argument("--model", default=None, help="chat model (default: RAG_MODEL)")
    return parser.parse_args(argv)


def qdrant_url() -> str:
    """Qdrant endpoint: ``QDRANT_URL`` from the environment, else localhost.

    The env override is the deliberate deviation from ``ask_cli.py``: the api
    container must reach the ``qdrant`` compose service at ``http://qdrant:6333``.
    """
    return os.environ.get("QDRANT_URL") or DEFAULT_QDRANT_URL


def build_pipeline(args: argparse.Namespace) -> ConversationPipeline:
    client = QdrantClient(url=qdrant_url(), timeout=5)
    resolved = load_registry(Path(DEFAULT_CONFIG), Path(DEFAULT_SOURCE_ROOT))
    detector = build_detector(resolved)
    retriever = build_retriever(client, args.collection, DEFAULT_MODE, detector)
    topics = load_topics(Path(DEFAULT_TOPICS))
    store = JsonConversationStore(Path(DEFAULT_STORE_DIR))
    answerer = AnswerPipeline(
        OpenAICompatibleClient(base_url=args.base_url, model=args.model),
        SourceCapabilities.from_config(),
    )
    return ConversationPipeline(retriever, store, topics, top_k=args.top_k, answerer=answerer)


def _serve_uvicorn(app, host: str, port: int) -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port)


def main(
    argv: list[str] | None = None,
    *,
    pipeline_factory=None,
    app_builder=None,
    run_server: bool = True,
    serve=None,
) -> int:
    args = parse_args(argv)
    factory = pipeline_factory or build_pipeline
    try:
        pipeline = factory(args)
        capabilities = SourceCapabilities.from_config()
    except (ApiException, OSError, ValueError) as exc:
        # Same posture as ask_cli: fail loudly with a message, non-zero exit.
        print(f"[api] ERROR: cannot build pipeline: {exc}", file=sys.stderr)
        return 1
    builder = app_builder or create_app
    app = builder(pipeline, capabilities)
    if run_server:
        (serve or _serve_uvicorn)(app, args.host, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
