"""Offline tests for ``scripts/run_api.py``.

The pipeline factory, app builder and server runner are injected so nothing
here touches Qdrant, an LLM, an API key, or a bound port. The FastAPI app is
asserted structurally (route paths) instead of by sending requests: the API's
request/response contract is already covered by ``tests/test_api.py``.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.rag.capability import SourceCapabilities
from scripts import run_api


def test_parse_args_defaults():
    args = run_api.parse_args([])

    assert args.host == "0.0.0.0"
    assert args.port == 8000
    assert args.top_k == 10
    assert args.collection == "islamic-sources-v3-kitab"
    assert args.base_url is None
    assert args.model is None


def test_parse_args_overrides():
    args = run_api.parse_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            "9000",
            "--top-k",
            "5",
            "--collection",
            "other-collection",
            "--base-url",
            "http://localhost:11434/v1",
            "--model",
            "qwen3.5:4b",
        ]
    )

    assert args.host == "127.0.0.1"
    assert args.port == 9000
    assert args.top_k == 5
    assert args.collection == "other-collection"
    assert args.base_url == "http://localhost:11434/v1"
    assert args.model == "qwen3.5:4b"


class FakePipeline:
    """Stands in for ``ConversationPipeline``; the API is only built here."""

    def ask(self, conversation_id, question, *, lang=None, sources=None):  # pragma: no cover
        raise AssertionError("no request is sent in these tests")


def test_main_builds_app_with_ask_and_health_routes():
    built: dict = {}

    def app_builder(pipeline, capabilities):
        app = FastAPI()
        built["pipeline"] = pipeline
        built["app"] = app
        return app

    code = run_api.main(
        [],
        pipeline_factory=lambda args: FakePipeline(),
        app_builder=app_builder,
        run_server=False,
    )

    assert code == 0
    assert isinstance(built["pipeline"], FakePipeline)
    assert isinstance(built["app"], FastAPI)


def test_main_passes_flags_to_factory_and_capabilities_to_app_builder():
    seen: dict = {}

    def factory(args):
        seen["args"] = args
        return FakePipeline()

    def app_builder(pipeline, capabilities):
        seen["capabilities"] = capabilities
        return FastAPI()

    code = run_api.main(
        [
            "--top-k",
            "3",
            "--collection",
            "other-collection",
            "--base-url",
            "http://localhost:11434/v1",
            "--model",
            "qwen3.5:4b",
        ],
        pipeline_factory=factory,
        app_builder=app_builder,
        run_server=False,
    )

    assert code == 0
    assert seen["args"].top_k == 3
    assert seen["args"].collection == "other-collection"
    assert seen["args"].base_url == "http://localhost:11434/v1"
    assert seen["args"].model == "qwen3.5:4b"
    # SourceCapabilities.from_config() is what enables §25 source-id validation.
    assert isinstance(seen["capabilities"], SourceCapabilities)


def test_main_serves_the_real_app_with_its_routes():
    captured: dict = {}

    def serve(app, host, port):
        captured.update(app=app, host=host, port=port)

    code = run_api.main(
        ["--host", "127.0.0.1", "--port", "9123"],
        pipeline_factory=lambda args: FakePipeline(),
        serve=serve,
    )

    assert code == 0
    assert isinstance(captured["app"], FastAPI)
    assert (captured["host"], captured["port"]) == ("127.0.0.1", 9123)
    paths = {route.path for route in captured["app"].routes}
    assert {"/api/v1/ask", "/health"} <= paths


def test_main_with_run_server_suppressed_returns_zero_and_never_serves():
    calls: list = []

    code = run_api.main(
        [],
        pipeline_factory=lambda args: FakePipeline(),
        serve=lambda *a, **kw: calls.append(a),
        run_server=False,
    )

    assert code == 0
    assert calls == []


def test_qdrant_url_reads_env_with_localhost_default(monkeypatch):
    monkeypatch.delenv("QDRANT_URL", raising=False)
    assert run_api.qdrant_url() == "http://localhost:6333"

    # docker compose points the api container at the qdrant service.
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    assert run_api.qdrant_url() == "http://qdrant:6333"


def test_module_documents_the_env_contract():
    doc = run_api.__doc__ or ""

    for token in (
        "OPENAI_API_KEY",
        "OPENAI_BASE_URL",
        "RAG_MODEL",
        "QDRANT_URL",
        "http://localhost:11434/v1",
        "qwen3.5:4b",
    ):
        assert token in doc


def test_main_returns_one_when_pipeline_cannot_be_built(capsys):
    def factory(args):
        raise OSError("qdrant is down")

    code = run_api.main([], pipeline_factory=factory, run_server=False)
    err = capsys.readouterr().err

    assert code == 1
    assert "cannot build pipeline" in err
    assert "qdrant is down" in err


