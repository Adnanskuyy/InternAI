from fastapi import FastAPI, HTTPException

from app.api.schemas import AskRequest
from app.context.pipeline import ConversationPipeline, TurnResult
from app.rag.llm import AnswerGenerationError


def create_app(pipeline: ConversationPipeline) -> FastAPI:
    app = FastAPI(title="Islamic RAG API", version="1.0.0")
    app.state.pipeline = pipeline

    @app.post("/api/v1/ask", response_model=TurnResult)
    def ask(req: AskRequest) -> TurnResult:
        conversation_id = req.conversation_id or "api-default"
        try:
            return pipeline.ask(conversation_id, req.question)
        except AnswerGenerationError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict:
        try:
            pipeline.retriever.client.get_collections()
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=503, detail=f"Qdrant unreachable: {exc}") from exc
        return {"status": "ok", "qdrant": True, "collection": pipeline.retriever.collection}

    return app
