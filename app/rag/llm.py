import os
from typing import Any, Protocol

import openai

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT_S = 600.0


def _env_timeout(default: float) -> float:
    """OPENAI_TIMEOUT_S override; unparseable values fall back to the default."""
    raw = os.environ.get("OPENAI_TIMEOUT_S")
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class LLMClient(Protocol):
    def complete(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.0,
        response_format: dict | None = None,
    ) -> str: ...


class LLMTransportError(RuntimeError):
    pass


class OpenAICompatibleClient:
    """LLMClient over any OpenAI-compatible chat completions endpoint.

    Some relays require a routing header (e.g. the opencode "go" tier rejects
    requests without ``x-opencode-session`` with a MissingSessionID error);
    ``OPENAI_SESSION_ID`` wires that without hardcoding any provider.
    """

    def __init__(
        self,
        *,
        client=None,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout_s: float | None = None,
        session_id: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY")
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL
        self.model = model if model is not None else os.environ.get("RAG_MODEL")
        self.timeout_s = (
            timeout_s if timeout_s is not None else _env_timeout(DEFAULT_TIMEOUT_S)
        )
        self.session_id = (
            session_id if session_id is not None else os.environ.get("OPENAI_SESSION_ID")
        )
        self._client = client

    def _sdk(self):
        if self._client is None:
            kwargs: dict[str, Any] = {
                "api_key": self.api_key,
                "base_url": self.base_url,
                "timeout": self.timeout_s,
            }
            if self.session_id:
                kwargs["default_headers"] = {"x-opencode-session": self.session_id}
            self._client = openai.OpenAI(**kwargs)
        return self._client

    def complete(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.0,
        response_format: dict | None = None,
    ) -> str:
        if not self.api_key:
            raise LLMTransportError(
                "OPENAI_API_KEY is not set; cannot call the LLM endpoint."
            )
        if not self.model:
            raise LLMTransportError(
                "RAG_MODEL is not set; cannot choose a chat completion model."
            )
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if response_format is not None:
            params["response_format"] = response_format
        try:
            response = self._sdk().chat.completions.create(**params)
        except openai.OpenAIError as exc:
            raise LLMTransportError(f"LLM request failed: {exc}") from exc
        return response.choices[0].message.content or ""