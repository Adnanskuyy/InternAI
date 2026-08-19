# Week 7 Answer & Verification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the `app/rag/` layer — Evidence Builder, OpenAI-compatible Answer Generator, Claim Verifier, Citation Validator — and wire it into the conversation pipeline so a question returns a §23-structured, verified answer.

**Architecture:** Five focused modules in a new `app/rag/` package (`evidence`, `llm`, `answer`, `citation`, `verifier`) composed by `app/rag/pipeline.py::AnswerPipeline`. The LLM is behind an `LLMClient` protocol; tests inject a fake client so the fast suite never touches the network. `AnswerPipeline` short-circuits to refusals when evidence is empty or the question names a disabled source. `ConversationPipeline` gains an optional `answerer`; when absent, behavior is unchanged.

**Tech Stack:** Python 3.12, pydantic 2, `openai>=1.0` (new dependency), Qdrant client, existing `app/retrieval/` and `app/context/` layers.

## Global Constraints

- Python `>=3.12`; models are pydantic `BaseModel` (v2) matching existing code style.
- New dependency: `openai>=1.0` added to `pyproject.toml` under `[project].dependencies`.
- LLM config via env only — never commit secrets: `OPENAI_API_KEY` (required for the real client), `OPENAI_BASE_URL` (default `https://api.openai.com/v1`), `RAG_MODEL` (default `gpt-4o-mini`).
- Fast test suite stays offline: every test injects a fake `LLMClient`; no test reads a real API key or opens a socket to an LLM.
- Evidence ids are sequential `EV-001`, `EV-002`, …; dedupe by `source_id` keeping the first occurrence; `raw_locator` passes through unchanged; default cap `max_evidence=8`.
- §23 shape: `answer{summary, sections[], conclusion}`, `evidences[]`, `confidence` ∈ `high|medium|low`, `limitations[]`, plus `verification`.
- Verification shape: `status` ∈ `passed|failed|inconclusive`, `citation_violations[]`, `unsupported_claims[]`.
- Empty-hits refusal text: `"Tidak ditemukan dalil yang relevan pada basis data saat ini."` — no LLM call.
- Disabled-source gate is keyword matching on the question text against exactly: `"fathul qarib"`, `"fathul mu'in"`, `"fathul"`, `"qarib"`, `"mu'in"` (case-insensitive). The classifier is not consulted.
- Raw source truth is never modified.
- Existing test conventions: `tests/test_*.py`, `slow` marker gated by `RUN_SLOW=1`, `tmp_path` fixtures.

---

## File Structure

**Create:**
- `app/rag/__init__.py` — empty package marker
- `app/rag/evidence.py` — `Evidence` model + `EvidenceBuilder`
- `app/rag/llm.py` — `LLMClient` protocol, `OpenAICompatibleClient`, `AnswerGenerationError`
- `app/rag/answer.py` — `AnswerSection`, `StructuredAnswer`, `AnswerGenerator` protocol, `OpenAICompatibleGenerator`, prompt builders
- `app/rag/citation.py` — `CitationReport`, `CitationValidator`
- `app/rag/verifier.py` — `VerificationReport`, `ClaimVerifier`
- `app/rag/pipeline.py` — `AnswerResult`, `AnswerPipeline`, `_disabled_sources`, refusal builders
- `scripts/ask_cli.py` — config-driven CLI
- `tests/test_evidence.py`, `tests/test_llm_client.py`, `tests/test_answer.py`, `tests/test_citation.py`, `tests/test_verifier.py`, `tests/test_answer_pipeline.py`

**Modify:**
- `app/context/pipeline.py` — optional `answerer` param + `TurnResult.answer`
- `tests/test_pipeline.py` — integration tests using the existing `_FakeStore`/`_FakeRetriever` helpers
- `pyproject.toml` — add `openai>=1.0`

**Report:**
- `docs/superpowers/reports/2026-08-19-week7-answer-report.md`

---

## Task 1: Evidence model and builder

**Files:**
- Create: `app/rag/__init__.py`
- Create: `app/rag/evidence.py`
- Test: `tests/test_evidence.py`

**Interfaces:**
- Produces: `class Evidence(BaseModel)` with fields `evidence_id: str`, `source_id: str`, `source_type: str`, `source_name: str`, `reference: str`, `arabic: str`, `indonesian: str | None`, `english: str | None`, `score: float`, `raw_locator: dict`.
- Produces: `class EvidenceBuilder` with `build(self, hits: list[RetrievalHit], *, max_evidence: int = 8) -> list[Evidence]`.
- Consumes: `RetrievalHit` from `app.retrieval.retriever` (fields `source_id`, `source_type`, `source_name`, `reference`, `arabic`, `indonesian`, `english`, `score`, `raw_locator`).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_evidence.py
from app.rag.evidence import Evidence, EvidenceBuilder
from app.retrieval.retriever import RetrievalHit


def _hit(source_id, *, rank=1, score=0.5):
    return RetrievalHit(
        rank=rank, score=score, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Baqarah [2]:183",
        arabic="a", indonesian="i", english=None, metadata={},
        raw_locator={"surah_id": 2, "verse_id": 183},
    )


def test_assigns_sequential_evidence_ids():
    evs = EvidenceBuilder().build([_hit("quran:2:183"), _hit("quran:2:185")])
    assert [e.evidence_id for e in evs] == ["EV-001", "EV-002"]


def test_dedupes_by_source_id_keeping_first():
    hits = [
        _hit("quran:2:183", rank=1, score=0.9),
        _hit("quran:2:183", rank=2, score=0.7),
        _hit("quran:2:185"),
    ]
    evs = EvidenceBuilder().build(hits)
    assert [e.source_id for e in evs] == ["quran:2:183", "quran:2:185"]
    assert evs[0].score == 0.9


def test_caps_at_max_evidence():
    hits = [_hit(f"quran:2:{i}") for i in range(1, 12)]
    evs = EvidenceBuilder().build(hits, max_evidence=3)
    assert len(evs) == 3
    assert evs[-1].evidence_id == "EV-003"


def test_passthrough_raw_locator():
    evs = EvidenceBuilder().build([_hit("quran:2:183")])
    assert evs[0].raw_locator == {"surah_id": 2, "verse_id": 183}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_evidence.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag'`

- [ ] **Step 3: Write minimal implementation**

```python
# app/rag/__init__.py
```

```python
# app/rag/evidence.py
from pydantic import BaseModel

from app.retrieval.retriever import RetrievalHit


class Evidence(BaseModel):
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None
    english: str | None
    score: float
    raw_locator: dict


class EvidenceBuilder:
    def build(self, hits: list[RetrievalHit], *, max_evidence: int = 8) -> list[Evidence]:
        seen: set[str] = set()
        out: list[Evidence] = []
        for hit in hits:
            if hit.source_id in seen:
                continue
            seen.add(hit.source_id)
            out.append(
                Evidence(
                    evidence_id=f"EV-{len(out) + 1:03d}",
                    source_id=hit.source_id,
                    source_type=hit.source_type,
                    source_name=hit.source_name,
                    reference=hit.reference,
                    arabic=hit.arabic,
                    indonesian=hit.indonesian,
                    english=hit.english,
                    score=hit.score,
                    raw_locator=hit.raw_locator,
                )
            )
            if len(out) >= max_evidence:
                break
        return out
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_evidence.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add app/rag/__init__.py app/rag/evidence.py tests/test_evidence.py
git commit -m "feat: evidence model and builder"
```

---

## Task 2: LLM client abstraction

**Files:**
- Create: `app/rag/llm.py`
- Modify: `pyproject.toml` (add `openai>=1.0`)
- Test: `tests/test_llm_client.py`

**Interfaces:**
- Produces: `class AnswerGenerationError(RuntimeError)`.
- Produces: `class LLMClient(Protocol)` with `complete(self, messages: list[dict]) -> str`.
- Produces: `class OpenAICompatibleClient` with `__init__(self, *, api_key: str, base_url: str = "https://api.openai.com/v1", model: str = "gpt-4o-mini", json_mode: bool = True)`, `from_env(cls, *, base_url: str | None = None, model: str | None = None) -> OpenAICompatibleClient`, and `complete(self, messages: list[dict]) -> str`. Attributes `api_key`, `base_url`, `model`, `json_mode`, `_client` (the OpenAI SDK client; `None` until lazily built).
- Consumes: the `openai` SDK only inside the lazy builder (`from openai import OpenAI`).

- [ ] **Step 1: Add the dependency**

Edit `pyproject.toml` so the `[project].dependencies` list contains `"openai>=1.0",` (e.g. between `"fastembed>=0.6",` and `"pydantic>=2.13.4",`), then run:

Run: `uv sync`
Expected: succeeds, `openai` installed.

- [ ] **Step 2: Write the failing test**

```python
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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_llm_client.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.llm'`

- [ ] **Step 4: Write minimal implementation**

```python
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
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_llm_client.py -v`
Expected: PASS (7 passed)

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock app/rag/llm.py tests/test_llm_client.py
git commit -m "feat: OpenAI-compatible LLM client with env config"
```

---

## Task 3: Answer generator

**Files:**
- Create: `app/rag/answer.py`
- Test: `tests/test_answer.py`

**Interfaces:**
- Consumes: `Evidence` from `app.rag.evidence`; `LLMClient`, `AnswerGenerationError` from `app.rag.llm`.
- Produces: `class AnswerSection(BaseModel)` with `text: str`, `evidence_ids: list[str]`.
- Produces: `class StructuredAnswer(BaseModel)` with `summary: str`, `sections: list[AnswerSection]`, `conclusion: str`.
- Produces: `class AnswerGenerator(Protocol)` with `generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer`.
- Produces: `class OpenAICompatibleGenerator` with `__init__(self, client: LLMClient)` and `generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer`. Raises `AnswerGenerationError` if JSON is still malformed after one retry.
- Produces: `ANSWER_SYSTEM_PROMPT: str` and `build_answer_messages(question: str, evidence: list[Evidence], language: str) -> list[dict]`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_answer.py
import json

import pytest

from app.rag.answer import OpenAICompatibleGenerator
from app.rag.evidence import EvidenceBuilder
from app.rag.llm import AnswerGenerationError
from app.retrieval.retriever import RetrievalHit


def _evidence():
    hit = RetrievalHit(
        rank=1, score=0.9, source_key="quran_id", source_id="quran:5:6",
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Ma'idah [5]:6",
        arabic="يَا أَيُّهَا", indonesian="Wahai orang-orang yang beriman", english=None,
        metadata={}, raw_locator={"surah_id": 5, "verse_id": 6},
    )
    return EvidenceBuilder().build([hit])


class FakeLLM:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.content


ANSWER_JSON = json.dumps(
    {
        "summary": "Ringkasan",
        "sections": [{"text": "Isi", "evidence_ids": ["EV-001"]}],
        "conclusion": "Kesimpulan",
    },
    ensure_ascii=False,
)


def test_generate_parses_structured_answer():
    gen = OpenAICompatibleGenerator(FakeLLM(ANSWER_JSON))
    answer = gen.generate("Bagaimana wudhu?", _evidence(), language="id")
    assert answer.summary == "Ringkasan"
    assert answer.sections[0].text == "Isi"
    assert answer.sections[0].evidence_ids == ["EV-001"]
    assert answer.conclusion == "Kesimpulan"


def test_user_message_contains_question_and_evidence():
    llm = FakeLLM(ANSWER_JSON)
    gen = OpenAICompatibleGenerator(llm)
    gen.generate("Bagaimana wudhu?", _evidence(), language="id")
    user = json.loads(llm.calls[0][1]["content"])
    assert user["question"] == "Bagaimana wudhu?"
    assert user["language"] == "id"
    assert user["evidence"][0]["evidence_id"] == "EV-001"
    assert user["evidence"][0]["reference"] == "QS. Al-Ma'idah [5]:6"


def test_malformed_json_retries_once_then_raises():
    llm = FakeLLM("not json")
    gen = OpenAICompatibleGenerator(llm)
    with pytest.raises(AnswerGenerationError):
        gen.generate("q", _evidence(), language="id")
    assert len(llm.calls) == 2


def test_valid_json_after_retry_succeeds():
    class RetryLLM(FakeLLM):
        def complete(self, messages):
            self.calls.append(messages)
            return "not json" if len(self.calls) == 1 else ANSWER_JSON

    answer = OpenAICompatibleGenerator(RetryLLM(ANSWER_JSON)).generate("q", _evidence(), language="id")
    assert answer.summary == "Ringkasan"


def test_invalid_schema_retries_then_raises():
    llm = FakeLLM(json.dumps({"summary": "x"}))
    gen = OpenAICompatibleGenerator(llm)
    with pytest.raises(AnswerGenerationError):
        gen.generate("q", _evidence(), language="id")
    assert len(llm.calls) == 2
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_answer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.answer'`

- [ ] **Step 3: Write minimal implementation**

```python
# app/rag/answer.py
import json
from typing import Protocol

from pydantic import BaseModel, ValidationError

from app.rag.evidence import Evidence
from app.rag.llm import LLMClient, AnswerGenerationError

ANSWER_SYSTEM_PROMPT = (
    "Kamu adalah penjelas dalil Islam. Kamu hanya menjawab berdasarkan evidence yang diberikan. "
    "Kamu TIDAK boleh menciptakan ayat, hadis, nomor, nama kitab, atau pendapat ulama. "
    "Kamu TIDAK boleh menyimpulkan hukum dari ketiadaan hasil retrieval. "
    "Jika evidence tidak cukup, nyatakan bahwa basis data saat ini belum cukup. "
    "Jika pertanyaan memerlukan kitab fiqh yang tidak tersedia pada sumber, nyatakan keterbatasan sumber. "
    "Jawab dalam bahasa yang sama dengan pertanyaan. "
    "Setiap bagian jawaban wajib mencantumkan evidence_id dari evidence yang diberikan. "
    'Balas HANYA dengan JSON bentuk: '
    '{"summary": string, "sections": [{"text": string, "evidence_ids": [string]}], "conclusion": string}'
)


class AnswerSection(BaseModel):
    text: str
    evidence_ids: list[str]


class StructuredAnswer(BaseModel):
    summary: str
    sections: list[AnswerSection]
    conclusion: str


def build_answer_messages(question: str, evidence: list[Evidence], language: str) -> list[dict]:
    payload = {
        "question": question,
        "language": language,
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "source_type": e.source_type,
                "reference": e.reference,
                "arabic": e.arabic,
                "indonesian": e.indonesian,
                "english": e.english,
            }
            for e in evidence
        ],
    }
    return [
        {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


class AnswerGenerator(Protocol):
    def generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer: ...


class OpenAICompatibleGenerator:
    def __init__(self, client: LLMClient):
        self.client = client

    def generate(self, question: str, evidence: list[Evidence], *, language: str) -> StructuredAnswer:
        messages = build_answer_messages(question, evidence, language)
        last_error: Exception | None = None
        for _ in range(2):
            content = self.client.complete(messages)
            try:
                data = json.loads(content)
                return StructuredAnswer.model_validate(data)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = exc
        raise AnswerGenerationError(f"malformed answer JSON after retry: {last_error}")
```

Note: `from typing import Protocol` is required — add it to the imports (the line above uses it in `class AnswerGenerator(Protocol)`).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_answer.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add app/rag/answer.py tests/test_answer.py
git commit -m "feat: structured answer generator with JSON retry"
```

---

## Task 4: Citation validator

**Files:**
- Create: `app/rag/citation.py`
- Test: `tests/test_citation.py`

**Interfaces:**
- Consumes: `StructuredAnswer` from `app.rag.answer`; `Evidence` from `app.rag.evidence`.
- Produces: `class CitationReport(BaseModel)` with `violations: list[str]`.
- Produces: `class CitationValidator` with `validate(self, answer: StructuredAnswer, evidence: list[Evidence]) -> CitationReport`.

Rules: (1) every cited `evidence_id` must exist in the evidence pack; (2) a cited token that is not in the pack but looks like a source id (`quran:`, `bukhari:`, `kitab:` prefixes) is reported as a format mistake.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_citation.py
from app.rag.answer import StructuredAnswer
from app.rag.citation import CitationValidator
from app.rag.evidence import EvidenceBuilder
from app.retrieval.retriever import RetrievalHit


def _evidence(*source_ids):
    hits = [
        RetrievalHit(
            rank=i, score=1.0, source_key="quran_id", source_id=sid,
            source_type="quran", source_name="Al-Quran", reference="r",
            arabic="a", indonesian="i", english=None, metadata={}, raw_locator={},
        )
        for i, sid in enumerate(source_ids, start=1)
    ]
    return EvidenceBuilder().build(hits)


def _answer(sections):
    return StructuredAnswer(summary="s", sections=sections, conclusion="c")


def test_all_cited_ids_exist_passes():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["EV-001"]}]), evs)
    assert report.violations == []


def test_unknown_evidence_id_reported():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["EV-999"]}]), evs)
    assert any("EV-999" in m for m in report.violations)


def test_source_id_instead_of_evidence_id_reported():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(_answer([{"text": "x", "evidence_ids": ["quran:2:183"]}]), evs)
    assert any("quran:2:183" in m for m in report.violations)


def test_multi_section_partial_violations():
    evs = _evidence("quran:2:183")
    report = CitationValidator().validate(
        _answer(
            [
                {"text": "a", "evidence_ids": ["EV-001"]},
                {"text": "b", "evidence_ids": ["EV-002"]},
            ]
        ),
        evs,
    )
    assert len(report.violations) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_citation.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.citation'`

- [ ] **Step 3: Write minimal implementation**

```python
# app/rag/citation.py
from pydantic import BaseModel

from app.rag.answer import StructuredAnswer
from app.rag.evidence import Evidence

_SOURCE_ID_PREFIXES = ("quran:", "bukhari:", "kitab:")


class CitationReport(BaseModel):
    violations: list[str]


class CitationValidator:
    def validate(self, answer: StructuredAnswer, evidence: list[Evidence]) -> CitationReport:
        by_id = {e.evidence_id: e for e in evidence}
        violations: list[str] = []
        for i, section in enumerate(answer.sections, start=1):
            for cited in section.evidence_ids:
                if cited in by_id:
                    continue
                if cited.startswith(_SOURCE_ID_PREFIXES):
                    violations.append(
                        f"section {i}: {cited!r} is a source_id, not an evidence_id; cite EV-xxx ids"
                    )
                else:
                    violations.append(f"section {i}: unknown evidence_id {cited!r}")
        return CitationReport(violations=violations)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_citation.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add app/rag/citation.py tests/test_citation.py
git commit -m "feat: deterministic citation validator"
```

---

## Task 5: Claim verifier

**Files:**
- Create: `app/rag/verifier.py`
- Test: `tests/test_verifier.py`

**Interfaces:**
- Consumes: `LLMClient` from `app.rag.llm`; `Evidence` from `app.rag.evidence`; `StructuredAnswer` from `app.rag.answer`; `CitationValidator` from `app.rag.citation`.
- Produces: `class VerificationReport(BaseModel)` with `status: Literal["passed", "failed", "inconclusive"]`, `citation_violations: list[str]`, `unsupported_claims: list[str]`.
- Produces: `class ClaimVerifier` with `__init__(self, client: LLMClient, citation_validator: CitationValidator | None = None)` and `verify(self, question: str, evidence: list[Evidence], answer: StructuredAnswer) -> VerificationReport`.
- Verdict mapping: `supported` → `passed`, `unsupported` → `failed`, anything else → `inconclusive`. Citation violations short-circuit before any LLM call. LLM failure after one retry → `inconclusive`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_verifier.py
import json

from app.rag.answer import StructuredAnswer
from app.rag.evidence import EvidenceBuilder
from app.rag.verifier import ClaimVerifier
from app.retrieval.retriever import RetrievalHit


class ScriptedLLM:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.contents.pop(0)


def _answer():
    return StructuredAnswer(
        summary="s", sections=[{"text": "x", "evidence_ids": ["EV-001"]}], conclusion="c"
    )


def _evidence():
    hit = RetrievalHit(
        rank=1, score=1.0, source_key="quran_id", source_id="quran:2:183",
        source_type="quran", source_name="Al-Quran", reference="r",
        arabic="a", indonesian="i", english=None, metadata={}, raw_locator={},
    )
    return EvidenceBuilder().build([hit])


def _verdict(**payload):
    return json.dumps(payload)


def test_supported_passes():
    llm = ScriptedLLM([_verdict(verdict="supported", unsupported_claims=[])])
    report = ClaimVerifier(llm).verify("q", _evidence(), _answer())
    assert report.status == "passed"


def test_unsupported_fails():
    llm = ScriptedLLM([_verdict(verdict="unsupported", unsupported_claims=["section 1: x"])])
    report = ClaimVerifier(llm).verify("q", _evidence(), _answer())
    assert report.status == "failed"
    assert report.unsupported_claims == ["section 1: x"]


def test_uncertain_inconclusive():
    llm = ScriptedLLM([_verdict(verdict="uncertain", unsupported_claims=[])])
    report = ClaimVerifier(llm).verify("q", _evidence(), _answer())
    assert report.status == "inconclusive"


def test_citation_violation_short_circuits_llm():
    answer = StructuredAnswer(
        summary="s", sections=[{"text": "x", "evidence_ids": ["EV-999"]}], conclusion="c"
    )
    llm = ScriptedLLM([])
    report = ClaimVerifier(llm).verify("q", _evidence(), answer)
    assert report.status == "failed"
    assert report.citation_violations
    assert llm.calls == []


def test_verifier_llm_failure_inconclusive():
    class BrokenLLM:
        def complete(self, messages):
            raise RuntimeError("boom")

    report = ClaimVerifier(BrokenLLM()).verify("q", _evidence(), _answer())
    assert report.status == "inconclusive"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_verifier.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.verifier'`

- [ ] **Step 3: Write minimal implementation**

```python
# app/rag/verifier.py
import json
from typing import Literal

from pydantic import BaseModel

from app.rag.answer import StructuredAnswer
from app.rag.citation import CitationValidator
from app.rag.evidence import Evidence
from app.rag.llm import LLMClient

VERIFIER_SYSTEM_PROMPT = (
    "Kamu adalah verifikator jawaban berbasis dalil. "
    "Periksa apakah setiap klaim pada setiap section jawaban didukung oleh evidence yang dikutip. "
    "Sebuah klaim dianggap tidak didukung jika isinya tidak ada atau bertentangan dengan evidence yang dikutip. "
    'Balas HANYA dengan JSON bentuk: '
    '{"verdict": "supported" | "unsupported" | "uncertain", "unsupported_claims": [string]}'
)


def _build_verify_messages(question: str, evidence: list[Evidence], answer: StructuredAnswer) -> list[dict]:
    payload = {
        "question": question,
        "answer": answer.model_dump(),
        "evidence": [
            {
                "evidence_id": e.evidence_id,
                "source_type": e.source_type,
                "reference": e.reference,
                "arabic": e.arabic,
                "indonesian": e.indonesian,
                "english": e.english,
            }
            for e in evidence
        ],
    }
    return [
        {"role": "system", "content": VERIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]


class VerificationReport(BaseModel):
    status: Literal["passed", "failed", "inconclusive"]
    citation_violations: list[str]
    unsupported_claims: list[str]


class ClaimVerifier:
    def __init__(self, client: LLMClient, citation_validator: CitationValidator | None = None):
        self.client = client
        self.citation_validator = citation_validator or CitationValidator()

    def verify(self, question: str, evidence: list[Evidence], answer: StructuredAnswer) -> VerificationReport:
        citation = self.citation_validator.validate(answer, evidence)
        if citation.violations:
            return VerificationReport(
                status="failed", citation_violations=citation.violations, unsupported_claims=[]
            )
        messages = _build_verify_messages(question, evidence, answer)
        for _ in range(2):
            try:
                content = self.client.complete(messages)
                data = json.loads(content)
                verdict = data["verdict"]
            except Exception:  # noqa: BLE001
                continue
            claims = data.get("unsupported_claims", [])
            if verdict == "supported":
                return VerificationReport(status="passed", citation_violations=[], unsupported_claims=claims)
            if verdict == "unsupported":
                return VerificationReport(status="failed", citation_violations=[], unsupported_claims=claims)
            return VerificationReport(status="inconclusive", citation_violations=[], unsupported_claims=claims)
        return VerificationReport(status="inconclusive", citation_violations=[], unsupported_claims=[])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_verifier.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add app/rag/verifier.py tests/test_verifier.py
git commit -m "feat: LLM claim verifier with citation short-circuit"
```

---

## Task 6: Answer pipeline with refusal gates

**Files:**
- Create: `app/rag/pipeline.py`
- Test: `tests/test_answer_pipeline.py`

**Interfaces:**
- Consumes: `AnswerGenerator`, `StructuredAnswer` from `app.rag.answer`; `ClaimVerifier`, `VerificationReport` from `app.rag.verifier`; `EvidenceBuilder` from `app.rag.evidence`; `RetrievalHit` from `app.retrieval.retriever`.
- Produces: `class AnswerResult(BaseModel)` with `conversation_id: str`, `question: str`, `language: str`, `answer: StructuredAnswer`, `evidences: list[Evidence]`, `confidence: Literal["high", "medium", "low"]`, `limitations: list[str]`, `verification: VerificationReport`.
- Produces: `def _disabled_sources(question: str) -> list[str]` — returns canonical names for matched keywords (`"Fathul Qarib"`, `"Fathul Mu'in"`, or `"Fathul Qarib/Fathul Mu'in"` for a bare `fathul` match).
- Produces: `class AnswerPipeline` with `__init__(self, generator: AnswerGenerator, verifier: ClaimVerifier, *, evidence_builder: EvidenceBuilder | None = None)` and `answer(self, question: str, hits: list[RetrievalHit], *, language: str, conversation_id: str) -> AnswerResult`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_answer_pipeline.py
import json

from app.rag.answer import OpenAICompatibleGenerator
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier
from app.retrieval.retriever import RetrievalHit


class ScriptedLLM:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.contents.pop(0)


def _hit(source_id="quran:5:6"):
    return RetrievalHit(
        rank=1, score=0.9, source_key="quran_id", source_id=source_id,
        source_type="quran", source_name="Al-Quran", reference="QS. Al-Ma'idah [5]:6",
        arabic="a", indonesian="Wahai orang-orang yang beriman", english=None,
        metadata={}, raw_locator={"surah_id": 5, "verse_id": 6},
    )


def _pipeline(contents):
    llm = ScriptedLLM(contents)
    return AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm)), llm


ANSWER_JSON = json.dumps(
    {"summary": "S", "sections": [{"text": "T", "evidence_ids": ["EV-001"]}], "conclusion": "C"},
    ensure_ascii=False,
)
VERDICT_JSON = json.dumps({"verdict": "supported", "unsupported_claims": []})


def test_full_answer_flow():
    pipeline, llm = _pipeline([ANSWER_JSON, VERDICT_JSON])
    result = pipeline.answer("Bagaimana wudhu?", [_hit()], language="id", conversation_id="c1")
    assert result.answer.summary == "S"
    assert result.evidences[0].evidence_id == "EV-001"
    assert result.confidence == "high"
    assert result.verification.status == "passed"
    assert len(llm.calls) == 2


def test_empty_hits_refusal_no_llm():
    pipeline, llm = _pipeline([])
    result = pipeline.answer("Bagaimana wudhu?", [], language="id", conversation_id="c1")
    assert result.answer.summary == ""
    assert result.answer.sections == []
    assert result.confidence == "low"
    assert result.limitations
    assert llm.calls == []


def test_disabled_source_refusal():
    pipeline, llm = _pipeline([])
    result = pipeline.answer(
        "Bagaimana menurut Fathul Mu'in soal ini?", [_hit()], language="id", conversation_id="c1"
    )
    assert result.confidence == "low"
    assert any("Fathul Mu'in" in lim for lim in result.limitations)
    assert llm.calls == []


def test_verification_failure_lowers_confidence():
    bad_verdict = json.dumps({"verdict": "unsupported", "unsupported_claims": ["section 1: klaim tidak didukung"]})
    pipeline, llm = _pipeline([ANSWER_JSON, bad_verdict])
    result = pipeline.answer("q", [_hit()], language="id", conversation_id="c1")
    assert result.confidence == "low"
    assert result.verification.status == "failed"
    assert result.limitations
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_answer_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.rag.pipeline'`

- [ ] **Step 3: Write minimal implementation**

```python
# app/rag/pipeline.py
from typing import Literal

from pydantic import BaseModel

from app.rag.answer import AnswerGenerator, StructuredAnswer
from app.rag.evidence import Evidence, EvidenceBuilder
from app.rag.verifier import ClaimVerifier, VerificationReport
from app.retrieval.retriever import RetrievalHit

_DISABLED_SOURCE_KEYWORDS = {
    "fathul qarib": "Fathul Qarib",
    "fathul mu'in": "Fathul Mu'in",
    "fathul": "Fathul Qarib/Fathul Mu'in",
    "qarib": "Fathul Qarib",
    "mu'in": "Fathul Mu'in",
}


def _disabled_sources(question: str) -> list[str]:
    lowered = question.lower()
    matched: list[str] = []
    for keyword, name in _DISABLED_SOURCE_KEYWORDS.items():
        if keyword in lowered and name not in matched:
            matched.append(name)
    return matched


class AnswerResult(BaseModel):
    conversation_id: str
    question: str
    language: str
    answer: StructuredAnswer
    evidences: list[Evidence]
    confidence: Literal["high", "medium", "low"]
    limitations: list[str]
    verification: VerificationReport


class AnswerPipeline:
    def __init__(
        self,
        generator: AnswerGenerator,
        verifier: ClaimVerifier,
        *,
        evidence_builder: EvidenceBuilder | None = None,
    ):
        self.generator = generator
        self.verifier = verifier
        self.evidence_builder = evidence_builder or EvidenceBuilder()

    def answer(self, question: str, hits: list[RetrievalHit], *, language: str, conversation_id: str) -> AnswerResult:
        missing = _disabled_sources(question)
        if missing:
            return self._refusal(
                conversation_id, question, language,
                [f"Source {', '.join(missing)} belum tersedia pada basis data saat ini."],
            )
        if not hits:
            return self._refusal(
                conversation_id, question, language,
                ["Tidak ditemukan dalil yang relevan pada basis data saat ini."],
            )
        evidence = self.evidence_builder.build(hits)
        answer = self.generator.generate(question, evidence, language=language)
        verification = self.verifier.verify(question, evidence, answer)
        limitations: list[str] = []
        confidence: Literal["high", "medium", "low"] = "high"
        if verification.status != "passed":
            confidence = "low"
            if verification.citation_violations:
                limitations.append("Verifikasi citation gagal: " + "; ".join(verification.citation_violations))
            if verification.unsupported_claims:
                limitations.append("Verifikasi klaim gagal: " + "; ".join(verification.unsupported_claims))
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=answer,
            evidences=evidence,
            confidence=confidence,
            limitations=limitations,
            verification=verification,
        )

    @staticmethod
    def _refusal(conversation_id: str, question: str, language: str, limitations: list[str]) -> AnswerResult:
        return AnswerResult(
            conversation_id=conversation_id,
            question=question,
            language=language,
            answer=StructuredAnswer(summary="", sections=[], conclusion=""),
            evidences=[],
            confidence="low",
            limitations=limitations,
            verification=VerificationReport(status="passed", citation_violations=[], unsupported_claims=[]),
        )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_answer_pipeline.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add app/rag/pipeline.py tests/test_answer_pipeline.py
git commit -m "feat: answer pipeline with refusal gates and confidence downgrade"
```

---

## Task 7: Conversation pipeline integration

**Files:**
- Modify: `app/context/pipeline.py` (imports, `TurnResult` fields, `__init__`, `ask()`)
- Modify: `tests/test_pipeline.py` (add integration tests using existing helpers)

**Interfaces:**
- Consumes: `AnswerPipeline`, `AnswerResult` from `app.rag.pipeline`.
- Produces: `TurnResult` gains `answer: AnswerResult | None = None`; `ConversationPipeline.__init__` gains `answerer: AnswerPipeline | None = None`; `ask()` populates `answer` when `answerer` is set.

- [ ] **Step 1: Write the failing tests** (append to `tests/test_pipeline.py`)

First add `import json` to the existing imports at the top of `tests/test_pipeline.py` (the file currently starts with `from app.context.pipeline import ConversationPipeline`), then append:

```python
class ScriptedLLM:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = []

    def complete(self, messages):
        self.calls.append(messages)
        return self.contents.pop(0)


def _answerer(contents):
    from app.rag.answer import OpenAICompatibleGenerator
    from app.rag.pipeline import AnswerPipeline
    from app.rag.verifier import ClaimVerifier

    llm = ScriptedLLM(contents)
    return AnswerPipeline(OpenAICompatibleGenerator(llm), ClaimVerifier(llm)), llm


ANSWER_JSON = json.dumps(
    {"summary": "S", "sections": [{"text": "T", "evidence_ids": ["EV-001"]}], "conclusion": "C"},
    ensure_ascii=False,
)
VERDICT_JSON = json.dumps({"verdict": "supported", "unsupported_claims": []})


def test_pipeline_with_answerer_populates_answer():
    hits = [_hit("quran_id", "quran:5:6")]
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": hits})
    answerer, llm = _answerer([ANSWER_JSON, VERDICT_JSON])
    pipeline = ConversationPipeline(store=_FakeStore(), retriever=retriever, answerer=answerer)
    result = pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    assert result.answer is not None
    assert result.answer.answer.summary == "S"
    assert result.answer.evidences[0].source_id == "quran:5:6"
    assert len(llm.calls) == 2


def test_pipeline_without_answerer_has_none_answer():
    result = _pipeline(_FakeRetriever({"x": [_hit("quran_id", "quran:5:6")]})).ask("c", "x")
    assert result.answer is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: FAIL — `ConversationPipeline.__init__()` got an unexpected keyword argument `answerer`

- [ ] **Step 3: Implement the integration**

Edit `app/context/pipeline.py`:

```python
from app.rag.pipeline import AnswerPipeline, AnswerResult
```

Add to `TurnResult`:

```python
    answer: AnswerResult | None = None
```

Change `__init__` signature and body:

```python
    def __init__(
        self,
        store: ConversationStore,
        retriever,
        *,
        classifier: LexiconClassifier | None = None,
        resolver: ContextResolver | None = None,
        rewriter: Rewriter | None = None,
        answerer: AnswerPipeline | None = None,
    ):
        self.store = store
        self.retriever = retriever
        self.classifier = classifier or LexiconClassifier()
        self.resolver = resolver or ContextResolver()
        self.rewriter = rewriter or RuleBasedRewriter()
        self.answerer = answerer
```

In `ask()`, immediately after the `if outcome.resolution_kind == "evidence_reference": ... else: ...` block (after `evidence_ids` is computed) and before `turn = TurnRecord(...)`, insert:

```python
        answer = None
        if self.answerer is not None:
            answer = self.answerer.answer(
                question, hits, language=language, conversation_id=conversation_id
            )
```

And pass `answer=answer` into the `TurnResult(...)` constructor at the end of `ask()`.

- [ ] **Step 4: Run the test suite to verify**

Run: `uv run pytest tests/test_pipeline.py tests/test_answer_pipeline.py tests/test_answer.py tests/test_verifier.py tests/test_citation.py tests/test_evidence.py tests/test_llm_client.py -v`
Expected: PASS — all tests, including the two new ones and all 13 pre-existing pipeline tests.

- [ ] **Step 5: Commit**

```bash
git add app/context/pipeline.py tests/test_pipeline.py
git commit -m "feat: wire optional answer pipeline into conversation pipeline"
```

---

## Task 8: CLI — ask_cli.py

**Files:**
- Create: `scripts/ask_cli.py`

**Interfaces:**
- Consumes: everything from Tasks 1–7; `HybridRetriever`, `MultilingualE5Embedder`, `BM25Tokenizer`, `ExactDetector`, `SynonymExpander`, `MODEL_CATALOG` from the existing retrieval layer; `JsonConversationStore`; `LexiconClassifier`, `ContextResolver`, `RuleBasedRewriter` from the context layer.
- Produces: a runnable `scripts/ask_cli.py` with flags `--question`, `--conversation-id`, `--qdrant-config`, `--synonyms`, `--store-dir`, `--base-url`, `--model`, `--top-k`, `--verbose`.

- [ ] **Step 1: Write the script**

```python
#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from qdrant_client import QdrantClient

from app.context.classifier import LexiconClassifier
from app.context.pipeline import ConversationPipeline
from app.context.resolver import ContextResolver
from app.context.rewriter import RuleBasedRewriter
from app.context.state import JsonConversationStore
from app.indexing.embedding import MultilingualE5Embedder
from app.rag.answer import OpenAICompatibleGenerator
from app.rag.llm import OpenAICompatibleClient
from app.rag.pipeline import AnswerPipeline
from app.rag.verifier import ClaimVerifier
from app.retrieval.bm25 import BM25Tokenizer
from app.retrieval.exact import ExactDetector
from app.retrieval.expansion import SynonymExpander
from app.retrieval.hybrid import HybridRetriever
from app.retrieval.models import MODEL_CATALOG


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _print_result(result, *, verbose: bool = False) -> None:
    out = [f"Q: {result.question}"]
    if result.answer.summary:
        out.append(f"Ringkasan: {result.answer.summary}")
    for i, section in enumerate(result.answer.sections, start=1):
        out.append(f"\n[{i}] {section.text}")
        out.append(f"    Evidence: {', '.join(section.evidence_ids)}")
    if result.answer.conclusion:
        out.append(f"\nKesimpulan: {result.answer.conclusion}")
    out.append(f"\nConfidence: {result.confidence}")
    if result.limitations:
        out.append("Limitations:")
        out.extend(f"  - {lim}" for lim in result.limitations)
    out.append(f"Verification: {result.verification.status}")
    if result.verification.citation_violations:
        out.extend("  " + v for v in result.verification.citation_violations)
    if result.verification.unsupported_claims:
        out.extend("  " + c for c in result.verification.unsupported_claims)
    if verbose:
        out.append("\nEvidence:")
        for e in result.evidences:
            indo = (e.indonesian or "")[:120]
            out.append(f"  {e.evidence_id} {e.source_id} {e.reference} - {indo}")
    print("\n".join(out))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ask the Islamic RAG pipeline and get a verified structured answer."
    )
    parser.add_argument("--question", default=None, help="single question to answer")
    parser.add_argument("--conversation-id", default=None, help="conversation id (persists state)")
    parser.add_argument("--qdrant-config", type=Path, default=PROJECT_ROOT / "config" / "qdrant.json")
    parser.add_argument("--synonyms", type=Path, default=PROJECT_ROOT / "config" / "synonyms.json")
    parser.add_argument("--store-dir", type=Path, default=PROJECT_ROOT / "data" / "conversations")
    parser.add_argument("--base-url", default=None, help="OpenAI-compatible base URL (default: $OPENAI_BASE_URL)")
    parser.add_argument("--model", default=None, help="model name (default: $RAG_MODEL)")
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    qdrant_cfg = _read_json(args.qdrant_config)
    try:
        client = QdrantClient(url=qdrant_cfg["url"], timeout=30)
        client.get_collections()
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot reach Qdrant at {qdrant_cfg['url']}: {exc}", file=sys.stderr)
        return 1

    collection = qdrant_cfg["collection"]
    production_key = next(
        k for k, v in MODEL_CATALOG.items() if v.model_id == qdrant_cfg["embedding_model"]
    )
    retriever = HybridRetriever(
        client,
        collection=collection,
        embedder=MultilingualE5Embedder(model_name=qdrant_cfg["embedding_model"]),
        spec=MODEL_CATALOG[production_key],
        sparse_encoder=BM25Tokenizer(),
        detector=ExactDetector.from_index(client, collection),
        expander=SynonymExpander(args.synonyms),
    )

    try:
        llm_client = OpenAICompatibleClient.from_env(base_url=args.base_url, model=args.model)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    answerer = AnswerPipeline(OpenAICompatibleGenerator(llm_client), ClaimVerifier(llm_client))
    store = JsonConversationStore(args.store_dir)
    pipeline = ConversationPipeline(
        store=store,
        retriever=retriever,
        classifier=LexiconClassifier(),
        resolver=ContextResolver(),
        rewriter=RuleBasedRewriter(),
        answerer=answerer,
    )

    conversation_id = args.conversation_id or "ask-cli"
    if args.question:
        _print_result(pipeline.ask(conversation_id, args.question), verbose=args.verbose)
        return 0

    print("Interactive mode (Ctrl-D to exit).")
    try:
        while True:
            question = input("> ")
            _print_result(pipeline.ask(conversation_id, question), verbose=args.verbose)
            print()
    except (EOFError, KeyboardInterrupt):
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Verify it imports and parses args**

Run: `uv run python scripts/ask_cli.py --help`
Expected: prints usage text, exit 0. (No network, no API key needed for `--help`.)

- [ ] **Step 3: Smoke test against real stack (optional, requires Qdrant + API key)**

Run: `uv run python scripts/ask_cli.py --question "Bagaimana tata cara wudhu?" --verbose`
Expected: a §23-shaped answer with evidence and `Verification: passed`. If `OPENAI_API_KEY` is unset, the script exits 1 with the env error message.

- [ ] **Step 4: Commit**

```bash
git add scripts/ask_cli.py
git commit -m "feat: ask CLI for verified structured answers"
```

---

## Task 9: Full suite, dependency check, and report

**Files:**
- Create: `docs/superpowers/reports/2026-08-19-week7-answer-report.md`

- [ ] **Step 1: Run the full fast test suite**

Run: `uv run pytest -q`
Expected: all tests pass, including the 6 new test files. The suite stays offline (no tests open a socket to an LLM).

- [ ] **Step 2: Confirm the new dependency is recorded**

Run: `uv run python -c "import importlib.metadata as m; print(m.version('openai'))"`
Expected: prints an `openai` version `>= 1.0`.

- [ ] **Step 3: Write the week 7 report**

```markdown
# Week 7 Report — Answer & Verification

**Date:** 2026-08-19
**Scope:** Pedoman §29 week 7: structured answer, claim verifier, citation validator.

## What shipped

- `app/rag/evidence.py` — `Evidence` (§21) + `EvidenceBuilder` (EV-001…, dedupe, cap 8, raw_locator passthrough)
- `app/rag/llm.py` — `LLMClient` protocol + `OpenAICompatibleClient` (env config: OPENAI_API_KEY / OPENAI_BASE_URL / RAG_MODEL)
- `app/rag/answer.py` — `AnswerGenerator` + `OpenAICompatibleGenerator` (§22 prompt, JSON retry)
- `app/rag/citation.py` — deterministic `CitationValidator` (unknown evidence_id / source_id-as-evidence)
- `app/rag/verifier.py` — LLM `ClaimVerifier` (supported/unsupported/uncertain; inconclusive on failure)
- `app/rag/pipeline.py` — `AnswerPipeline` with source-capability gate (§26) + empty-hits refusal (§22)
- `app/context/pipeline.py` — optional `answerer`; `TurnResult.answer`
- `scripts/ask_cli.py` — config-driven CLI with interactive/one-shot modes
- New dependency: `openai>=1.0`

## Test results

- Fast suite: N passed, 0 failed (6 new test files added; suite runs offline with fake LLM clients).
- No network, no API key required by any test.

## Verification behavior

- Citation violations → `verification.status = "failed"`, confidence `low`, limitation appended.
- Unsupported claims → `verification.status = "failed"`, confidence `low`, limitation appended.
- Verifier LLM failure → `inconclusive`, confidence `low`.
- Refusal (disabled source / empty hits) → no LLM call; confidence `low`; limitation text explains why.

## Retrospective

- The refusal gates mean the LLM is never asked to answer without evidence — consistent with §22.
- Verification reports and downgrades confidence; it does not rewrite answers (deferred).
- FastAPI (§25) and the answer-quality eval harness (§28) remain week 8 work.
```

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/reports/2026-08-19-week7-answer-report.md
git commit -m "docs: week 7 answer & verification report"
```

---

## Self-Review Checklist

- [ ] **Spec coverage:** every section of `2026-08-19-islamic-rag-week7-answer-design.md` maps to a task — §21 evidence (T1), LLM (T2), §22/§23 generator + shape (T3), citation (T4), verification (T5), gates/refusals (§26) + `AnswerResult` (T6), pipeline integration (T7), CLI (T8), report + dep (T9).
- [ ] **Placeholder scan:** no TBD/TODO; every step has real code or a concrete command.
- [ ] **Type consistency:** `AnswerPipeline.answer(question, hits, *, language, conversation_id)` is used identically in T6 tests, T6 impl, T7 integration, and T8 CLI. `VerificationReport.status` values (`passed|failed|inconclusive`) match across T5/T6. `AnswerResult` fields are identical in T6 impl and T9 report.