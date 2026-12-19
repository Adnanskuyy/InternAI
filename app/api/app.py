"""FastAPI application for InternAI (v2 Week 8).

Spec: docs/superpowers/specs/2026-12-13-v2-week8-api-evaluation-design.md §5.2.

The app is built by ``create_app(pipeline, capabilities)`` so callers (CLI,
compose, tests) own wiring. Nothing here touches Qdrant or an LLM at import or
construction time; only a request does.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from app.api.convert import to_ask_response
from app.api.schemas import AskRequest, AskResponse, HealthResponse
from app.context.pipeline import ConversationPipeline
from app.rag.answer import AnswerGenerationError
from app.rag.capability import DEFAULT_CONFIG_PATH, SourceCapabilities
from app.rag.llm import LLMTransportError

DEFAULT_CONVERSATION_ID = "api-default"


def _probe_target(pipeline) -> tuple[Any, str]:
    """Return (client, collection) from the pipeline's retriever.

    ``ConversationPipeline`` keeps its retriever private and the retrievers keep
    their Qdrant client/collection private too, so the probe reads them by
    attribute (``_client`` / ``_collection`` on ``BalancedRetriever``) instead of
    growing the core API for a health check. Fakes only need those two names.
    """
    retriever = getattr(pipeline, "_retriever", None)
    client = getattr(retriever, "_client", None) or getattr(retriever, "client", None)
    collection = (
        getattr(retriever, "_collection", None)
        or getattr(retriever, "collection", "")
        or ""
    )
    return client, collection


def registry_ids(path: Path | str | None = None) -> set[str]:
    """Every id declared in ``config/sources.json``, enabled or not.

    ``SourceCapabilities`` only knows the ENABLED set, so the registry truth is
    read from the config file. A disabled id (e.g. ``fathul_muin``) is still a
    valid request value — availability is the §26 capability gate's job.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    return {source["id"] for source in payload.get("sources", [])}


def create_app(
    pipeline: ConversationPipeline,
    capabilities: SourceCapabilities | None = None,
) -> FastAPI:
    app = FastAPI(title="InternAI Islamic RAG API", version="2.0.0")
    # Validation is opt-in with ``capabilities``; without them the factory stays
    # usable offline in tests and never reads config.
    known_sources = registry_ids() if capabilities is not None else None

    @app.post("/api/v1/ask", response_model=AskResponse)
    def ask(request: AskRequest) -> AskResponse:
        sources = request.options.sources if request.options is not None else None
        if sources is not None and known_sources is not None:
            for source_id in sources:
                if source_id not in known_sources:
                    raise HTTPException(
                        status_code=422, detail=f"unknown source id: {source_id}"
                    )
        try:
            turn = pipeline.ask(
                request.conversation_id or DEFAULT_CONVERSATION_ID,
                request.question,
                sources=sources,
            )
        except (AnswerGenerationError, LLMTransportError) as exc:
            # D7: upstream LLM failures are 502s; the API never fabricates an answer.
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return to_ask_response(turn)

    @app.get("/health", response_model=HealthResponse)
    def health():
        """Fast, deterministic readiness probe: Qdrant only, never the LLM (D4)."""
        client, collection = _probe_target(pipeline)
        reachable = False
        if client is not None:
            try:
                if collection:
                    client.get_collection(collection)
                else:
                    client.get_collections()
                reachable = True
            except Exception:  # noqa: BLE001 - any client failure means "not ready"
                reachable = False
        if not reachable:
            return JSONResponse(
                status_code=503,
                content={"status": "degraded", "qdrant": False, "collection": collection},
            )
        return HealthResponse(status="ok", qdrant=True, collection=collection)

    return app
