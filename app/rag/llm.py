# app/rag/llm.py
import os
from typing import Protocol

import httpx


class AnswerGenerationError(RuntimeError):
    pass


class LLMClient(Protocol):
    def complete(self, messages: list[dict]) -> str: ...


class OpenAICompatibleClient:
    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4o-mini",
        json_mode: bool = True,
        timeout: float = 1800.0,
        max_tokens: int = 8192,
        no_think: bool = True,
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.json_mode = json_mode
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.no_think = no_think
        self._client = None

    @classmethod
    def from_env(cls, *, base_url: str | None = None, model: str | None = None) -> "OpenAICompatibleClient":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        json_mode = os.environ.get("RAG_JSON_MODE", "true").strip().lower() not in ("0", "false", "no", "off")
        try:
            timeout = float(os.environ.get("RAG_TIMEOUT", "1800"))
        except ValueError:
            timeout = 1800.0
        try:
            max_tokens = int(os.environ.get("RAG_MAX_TOKENS", "8192"))
        except ValueError:
            max_tokens = 8192
        no_think = os.environ.get("RAG_NO_THINK", "true").strip().lower() not in ("0", "false", "no", "off")
        return cls(
            api_key=api_key,
            base_url=base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            model=model or os.environ.get("RAG_MODEL", "gpt-4o-mini"),
            json_mode=json_mode,
            timeout=timeout,
            max_tokens=max_tokens,
            no_think=no_think,
        )

    def _ensure_client(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=self.timeout)
        return self._client

    def complete(self, messages: list[dict]) -> str:
        if self.no_think and self._is_ollama_base():
            return self._complete_native(messages)
        client = self._ensure_client()
        if self.no_think:
            messages = self._with_no_think(messages)
        kwargs = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": self.max_tokens}
        if self.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise AnswerGenerationError(f"LLM request failed: {exc}") from exc
        content = resp.choices[0].message.content or ""
        if not content:
            raise AnswerGenerationError("empty LLM response")
        return content

    def _is_ollama_base(self) -> bool:
        return ":11434" in self.base_url

    def _complete_native(self, messages: list[dict]) -> str:
        url = self.base_url.replace("/v1", "").rstrip("/") + "/api/chat"
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": 0, "num_predict": self.max_tokens},
        }
        if self.json_mode:
            payload["format"] = "json"
        try:
            resp = httpx.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise AnswerGenerationError(f"LLM request failed: {exc}") from exc
        content = (data.get("message") or {}).get("content") or ""
        if not content:
            raise AnswerGenerationError("empty LLM response")
        return content

    @staticmethod
    def _with_no_think(messages: list[dict]) -> list[dict]:
        for i, m in enumerate(messages):
            if m.get("role") == "system":
                copied = [dict(mm) for mm in messages]
                copied[i] = {**m, "content": f"{m['content']}\n/no_think"}
                return copied
        return [{"role": "system", "content": "/no_think"}, *messages]
