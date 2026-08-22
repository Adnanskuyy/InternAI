# tests/test_llm_client.py
import pytest

import app.rag.llm as llm_module
from app.rag.llm import OpenAICompatibleClient, AnswerGenerationError


class _FakeMessage:
    def __init__(self, content="hello"):
        self.content = content


class _FakeChoice:
    def __init__(self, content="hello"):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content="hello"):
        self.choices = [_FakeChoice(content)]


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
    assert create.kwargs["messages"] == [
        {"role": "system", "content": "/no_think"},
        {"role": "user", "content": "hi"},
    ]
    assert create.kwargs["response_format"] == {"type": "json_object"}
    assert create.kwargs["max_tokens"] == 8192


def test_complete_appends_no_think_to_system_message():
    create = _FakeCreate(response=_FakeResponse())
    client = _client(create)
    client.complete(
        [{"role": "system", "content": "You are helpful."}, {"role": "user", "content": "hi"}]
    )
    assert create.kwargs["messages"] == [
        {"role": "system", "content": "You are helpful.\n/no_think"},
        {"role": "user", "content": "hi"},
    ]


def test_complete_no_think_disabled_keeps_messages():
    create = _FakeCreate(response=_FakeResponse())
    client = _client(create)
    client.no_think = False
    client.complete([{"role": "user", "content": "hi"}])
    assert create.kwargs["messages"] == [{"role": "user", "content": "hi"}]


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
    create = _FakeCreate(response=_FakeResponse(content=""))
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


def test_from_env_json_mode_default_true(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("RAG_JSON_MODE", raising=False)
    c = OpenAICompatibleClient.from_env()
    assert c.json_mode is True


def test_from_env_json_mode_disabled(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_JSON_MODE", "false")
    c = OpenAICompatibleClient.from_env()
    assert c.json_mode is False


def test_from_env_json_mode_case_insensitive(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_JSON_MODE", "OFF")
    c = OpenAICompatibleClient.from_env()
    assert c.json_mode is False


def test_from_env_timeout_default(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("RAG_TIMEOUT", raising=False)
    c = OpenAICompatibleClient.from_env()
    assert c.timeout == 1800.0


def test_from_env_timeout_custom(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_TIMEOUT", "300")
    c = OpenAICompatibleClient.from_env()
    assert c.timeout == 300.0


def test_from_env_timeout_invalid_falls_back(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_TIMEOUT", "abc")
    c = OpenAICompatibleClient.from_env()
    assert c.timeout == 1800.0


def test_from_env_max_tokens_default(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("RAG_MAX_TOKENS", raising=False)
    c = OpenAICompatibleClient.from_env()
    assert c.max_tokens == 8192


def test_from_env_max_tokens_custom(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_MAX_TOKENS", "512")
    c = OpenAICompatibleClient.from_env()
    assert c.max_tokens == 512


def test_from_env_max_tokens_invalid_falls_back(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_MAX_TOKENS", "lots")
    c = OpenAICompatibleClient.from_env()
    assert c.max_tokens == 8192


def test_from_env_no_think_default_true(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.delenv("RAG_NO_THINK", raising=False)
    c = OpenAICompatibleClient.from_env()
    assert c.no_think is True


def test_from_env_no_think_disabled(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("RAG_NO_THINK", "0")
    c = OpenAICompatibleClient.from_env()
    assert c.no_think is False


class _FakeNativeResponse:
    def __init__(self, data, error=None):
        self._data = data
        self._error = error

    def raise_for_status(self):
        if self._error:
            raise self._error
        return None

    def json(self):
        return self._data


def test_complete_uses_ollama_native_with_think_false(monkeypatch):
    captured = {}

    def fake_post(url, json=None, timeout=None):
        captured["url"] = url
        captured["payload"] = json
        captured["timeout"] = timeout
        return _FakeNativeResponse({"message": {"role": "assistant", "content": "hello"}})

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    client = OpenAICompatibleClient(api_key="test", base_url="http://localhost:11434/v1", model="qwen3.5:4b")
    messages = [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]
    assert client.complete(messages) == "hello"
    assert captured["url"] == "http://localhost:11434/api/chat"
    payload = captured["payload"]
    assert payload["model"] == "qwen3.5:4b"
    assert payload["messages"] == messages
    assert payload["think"] is False
    assert payload["stream"] is False
    assert payload["format"] == "json"
    assert payload["options"] == {"temperature": 0, "num_predict": 8192}


def test_complete_native_omits_format_when_json_mode_off(monkeypatch):
    captured = {}

    def fake_post(url, json=None, timeout=None):
        captured["payload"] = json
        return _FakeNativeResponse({"message": {"content": "ok"}})

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    client = OpenAICompatibleClient(
        api_key="test", base_url="http://localhost:11434/v1", model="m", json_mode=False
    )
    client.complete([{"role": "user", "content": "hi"}])
    assert "format" not in captured["payload"]


def test_complete_openai_path_when_no_think_disabled(monkeypatch):
    def fail_post(*args, **kwargs):
        raise AssertionError("native path must not be used")

    monkeypatch.setattr(llm_module.httpx, "post", fail_post)
    create = _FakeCreate(response=_FakeResponse())
    client = OpenAICompatibleClient(api_key="test", base_url="http://localhost:11434/v1", model="m")
    client.no_think = False
    client._client = _FakeOpenAI(create)
    client.complete([{"role": "user", "content": "hi"}])
    assert create.kwargs["messages"] == [{"role": "user", "content": "hi"}]


def test_complete_openai_path_when_not_ollama(monkeypatch):
    def fail_post(*args, **kwargs):
        raise AssertionError("native path must not be used")

    monkeypatch.setattr(llm_module.httpx, "post", fail_post)
    create = _FakeCreate(response=_FakeResponse())
    client = _client(create)
    client.complete([{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}])
    assert create.kwargs["messages"][0]["content"].endswith("/no_think")


def test_complete_native_empty_content_raises(monkeypatch):
    monkeypatch.setattr(
        llm_module.httpx,
        "post",
        lambda url, json=None, timeout=None: _FakeNativeResponse({"message": {"content": ""}}),
    )
    client = OpenAICompatibleClient(api_key="test", base_url="http://localhost:11434/v1", model="m")
    with pytest.raises(AnswerGenerationError):
        client.complete([{"role": "user", "content": "hi"}])


def test_complete_native_transport_error_wrapped(monkeypatch):
    def fake_post(url, json=None, timeout=None):
        raise llm_module.httpx.ConnectError("boom")

    monkeypatch.setattr(llm_module.httpx, "post", fake_post)
    client = OpenAICompatibleClient(api_key="test", base_url="http://localhost:11434/v1", model="m")
    with pytest.raises(AnswerGenerationError, match="LLM request failed"):
        client.complete([{"role": "user", "content": "hi"}])
