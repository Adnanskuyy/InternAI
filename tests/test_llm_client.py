# tests/test_llm_client.py
import pytest

from app.rag.llm import OpenAICompatibleClient, AnswerGenerationError


class _FakeMessage:
    content = "hello"


class _FakeChoice:
    message = _FakeMessage()


class _FakeResponse:
    choices = [_FakeChoice()]


class _FakeCreate:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.kwargs = None

    def __call__(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


class _FakeOpenAI:
    def __init__(self, create):
        self.chat = type("Chat", (), {"completions": type("C", (), {"create": create})()})()


def _client(create):
    c = OpenAICompatibleClient(api_key="test", base_url="http://localhost:0/v1", model="m")
    c._client = _FakeOpenAI(create)
    return c


def test_complete_passes_expected_args():
    create = _FakeCreate(response=_FakeResponse())
    client = _client(create)
    assert client.complete([{"role": "user", "content": "hi"}]) == "hello"
    assert create.kwargs["model"] == "m"
    assert create.kwargs["temperature"] == 0
    assert create.kwargs["messages"] == [{"role": "user", "content": "hi"}]
    assert create.kwargs["response_format"] == {"type": "json_object"}


def test_json_mode_false_omits_response_format():
    create = _FakeCreate(response=_FakeResponse())
    client = _client(create)
    client.json_mode = False
    client.complete([])
    assert "response_format" not in create.kwargs


def test_transport_error_wrapped():
    create = _FakeCreate(error=RuntimeError("boom"))
    client = _client(create)
    with pytest.raises(AnswerGenerationError):
        client.complete([])


def test_empty_content_raises():
    create = _FakeCreate(response=_FakeResponse())
    create.response.choices[0].message.content = ""
    client = _client(create)
    with pytest.raises(AnswerGenerationError):
        client.complete([])


def test_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:1/v1")
    monkeypatch.setenv("RAG_MODEL", "model-x")
    c = OpenAICompatibleClient.from_env()
    assert c.api_key == "k"
    assert c.base_url == "http://localhost:1/v1"
    assert c.model == "model-x"


def test_from_env_defaults(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("RAG_MODEL", raising=False)
    c = OpenAICompatibleClient.from_env()
    assert c.base_url == "https://api.openai.com/v1"
    assert c.model == "gpt-4o-mini"


def test_from_env_requires_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError):
        OpenAICompatibleClient.from_env()
