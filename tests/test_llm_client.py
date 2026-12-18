from types import SimpleNamespace

import httpx
import openai
import pytest

from app.rag import llm
from app.rag.llm import LLMTransportError, OpenAICompatibleClient


class StubCompletions:
    def __init__(self, content: str = "{}", error: Exception | None = None):
        self.calls: list[dict] = []
        self._content = content
        self._error = error

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self._content))])


class StubSDK:
    def __init__(self, content: str = "{}", error: Exception | None = None):
        self.completions = StubCompletions(content=content, error=error)
        self.chat = SimpleNamespace(completions=self.completions)


def test_complete_passes_model_and_messages(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    stub = StubSDK(content="hello")
    client = OpenAICompatibleClient(client=stub)
    messages = [{"role": "user", "content": "hi"}]

    assert client.complete(messages) == "hello"
    call = stub.completions.calls[0]
    assert call["model"] == "gpt-test"
    assert call["messages"] == messages


def test_explicit_arguments_override_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-env")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://env.test/v1")
    monkeypatch.setenv("RAG_MODEL", "env-model")
    client = OpenAICompatibleClient(
        client=StubSDK(), api_key="sk-explicit",
        base_url="https://explicit.test/v1", model="explicit-model",
    )

    assert client.api_key == "sk-explicit"
    assert client.base_url == "https://explicit.test/v1"
    assert client.model == "explicit-model"


def test_base_url_falls_back_to_openai_default(monkeypatch):
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")

    assert OpenAICompatibleClient(client=StubSDK()).base_url == "https://api.openai.com/v1"


def test_missing_api_key_raises_before_request(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    stub = StubSDK()

    with pytest.raises(LLMTransportError, match="OPENAI_API_KEY"):
        OpenAICompatibleClient(client=stub).complete([{"role": "user", "content": "hi"}])
    assert stub.completions.calls == []


def test_missing_model_raises_before_request(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.delenv("RAG_MODEL", raising=False)
    stub = StubSDK()

    with pytest.raises(LLMTransportError, match="RAG_MODEL"):
        OpenAICompatibleClient(client=stub).complete([{"role": "user", "content": "hi"}])
    assert stub.completions.calls == []


def test_sdk_transport_error_is_wrapped(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    cause = openai.APIConnectionError(request=httpx.Request("POST", "https://example.test/v1"))
    stub = StubSDK(error=cause)

    with pytest.raises(LLMTransportError, match="Connection error") as excinfo:
        OpenAICompatibleClient(client=stub).complete([{"role": "user", "content": "hi"}])
    assert excinfo.value.__cause__ is cause


def test_temperature_and_response_format_pass_through(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    stub = StubSDK()
    client = OpenAICompatibleClient(client=stub)

    client.complete([{"role": "user", "content": "hi"}])
    client.complete([{"role": "user", "content": "hi"}], temperature=0.7,
                    response_format={"type": "json_object"})

    default_call, explicit_call = stub.completions.calls
    assert default_call["temperature"] == 0.0
    assert "response_format" not in default_call
    assert explicit_call["temperature"] == 0.7
    assert explicit_call["response_format"] == {"type": "json_object"}


def test_response_format_omitted_when_not_requested(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    stub = StubSDK()

    OpenAICompatibleClient(client=stub).complete([{"role": "user", "content": "hi"}])

    assert "response_format" not in stub.completions.calls[0]


def test_production_client_builds_openai_sdk_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    stub = StubSDK(content="built")
    seen: list[dict] = []

    def factory(**kwargs):
        seen.append(kwargs)
        return stub

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    client = OpenAICompatibleClient()

    assert client.complete([{"role": "user", "content": "one"}]) == "built"
    assert client.complete([{"role": "user", "content": "two"}]) == "built"
    assert seen == [
        {"api_key": "sk-test", "base_url": "https://example.test/v1", "timeout": 600.0}
    ]
    assert stub.completions.calls[0]["model"] == "gpt-test"


def test_timeout_defaults_to_600s_when_env_unset(monkeypatch):
    monkeypatch.delenv("OPENAI_TIMEOUT_S", raising=False)

    assert OpenAICompatibleClient().timeout_s == 600.0


def test_timeout_env_override(monkeypatch):
    monkeypatch.setenv("OPENAI_TIMEOUT_S", "1800")

    assert OpenAICompatibleClient().timeout_s == 1800.0


def test_timeout_explicit_argument_overrides_env(monkeypatch):
    monkeypatch.setenv("OPENAI_TIMEOUT_S", "1800")

    assert OpenAICompatibleClient(timeout_s=42.0).timeout_s == 42.0


def test_timeout_invalid_env_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("OPENAI_TIMEOUT_S", "not-a-number")

    assert OpenAICompatibleClient().timeout_s == 600.0


def test_sdk_timeout_env_is_passed_to_the_openai_sdk(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    monkeypatch.setenv("OPENAI_TIMEOUT_S", "1800")
    seen: list[dict] = []

    def factory(**kwargs):
        seen.append(kwargs)
        return StubSDK(content="ok")

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    client = OpenAICompatibleClient()

    assert client.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert seen == [
        {"api_key": "sk-test", "base_url": "https://example.test/v1", "timeout": 1800.0}
    ]


def test_session_header_env_adds_default_headers(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://go.test/v1")
    monkeypatch.setenv("RAG_MODEL", "m")
    monkeypatch.setenv("OPENAI_SESSION_ID", "internai-w8")
    seen: list[dict] = []

    def factory(**kwargs):
        seen.append(kwargs)
        return StubSDK(content="ok")

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    client = OpenAICompatibleClient()

    assert client.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert seen == [
        {
            "api_key": "sk-test",
            "base_url": "https://go.test/v1",
            "timeout": 600.0,
            "default_headers": {"x-opencode-session": "internai-w8"},
        }
    ]


def test_session_header_explicit_argument_overrides_env(monkeypatch):
    monkeypatch.setenv("OPENAI_SESSION_ID", "from-env")
    client = OpenAICompatibleClient(session_id="explicit")
    assert client.session_id == "explicit"


def test_no_session_env_keeps_sdk_kwargs_clean(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("RAG_MODEL", "gpt-test")
    monkeypatch.delenv("OPENAI_SESSION_ID", raising=False)
    seen: list[dict] = []

    def factory(**kwargs):
        seen.append(kwargs)
        return StubSDK(content="ok")

    monkeypatch.setattr(llm.openai, "OpenAI", factory)
    client = OpenAICompatibleClient()

    client.complete([{"role": "user", "content": "hi"}])

    assert seen == [
        {"api_key": "sk-test", "base_url": "https://example.test/v1", "timeout": 600.0}
    ]
