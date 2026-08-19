# app/rag/llm.py
import os
from typing import Protocol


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
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.json_mode = json_mode
        self._client = None

    @classmethod
    def from_env(cls, *, base_url: str | None = None, model: str | None = None) -> "OpenAICompatibleClient":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")
        return cls(
            api_key=api_key,
            base_url=base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            model=model or os.environ.get("RAG_MODEL", "gpt-4o-mini"),
        )

    def _ensure_client(self):
        if self._client is None:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def complete(self, messages: list[dict]) -> str:
        client = self._ensure_client()
        kwargs = {"model": self.model, "messages": messages, "temperature": 0}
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
