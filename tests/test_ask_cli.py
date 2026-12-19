"""Offline tests for ``scripts/ask_cli.py``.

Pipeline construction is injected (``pipeline_factory=``) so nothing here
touches Qdrant, the network, or an API key. Interactive stdin mode is
implemented but only smoke-covered through argument parsing, as agreed in the
Week 7 plan; the one-shot path is rendered end to end with fakes.
"""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest

from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    StructuredAnswer,
    VerificationReport,
)
from app.rag.evidence import Evidence
from app.rag.llm import LLMTransportError
from scripts import ask_cli

ANSWER = StructuredAnswer(
    summary="Haji wajib bagi muslim yang mampu.",
    sections=[
        AnswerSection(
            text="Haji diwajibkan sekali seumur hidup bagi yang mampu.",
            evidence_ids=["EV-001"],
        )
    ],
    conclusion="Kesimpulannya, haji wajib bagi yang mampu.",
)

EVIDENCE = Evidence(
    evidence_id="EV-001",
    source_id="kitab:fathul-qorib-terjemah:page-pdf-0133",
    source_type="kitab",
    source_name="Fathul Qarib",
    reference="Fathul Qarib, hal. 133",
    arabic="",
    indonesian="Haji adalah menuju Baitullah untuk menunaikan manasik.",
    score=0.91,
)

RESULT = AnswerResult(
    conversation_id="c1",
    question="Bagaimana tata cara ibadah haji?",
    language="id",
    answer=ANSWER,
    evidences=[EVIDENCE],
    confidence="high",
    limitations=[],
    verification=VerificationReport(
        status="passed", citation_violations=[], unsupported_claims=[]
    ),
)


class FakePipeline:
    def __init__(self, answer_result: AnswerResult | None = RESULT, error: Exception | None = None):
        self.answer_result = answer_result
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def ask(self, conversation_id, question, *, lang=None):
        self.calls.append((conversation_id, question))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(answer=self.answer_result)


def test_parse_args_one_shot_defaults():
    args = ask_cli.parse_args(["--question", "Apa itu najis?"])

    assert args.question == "Apa itu najis?"
    assert args.conversation_id is None
    assert args.base_url is None
    assert args.model is None
    assert args.top_k == 10
    assert args.collection == "islamic-sources-v3-kitab"


def test_parse_args_interactive_and_overrides():
    args = ask_cli.parse_args(
        [
            "--conversation-id",
            "c9",
            "--base-url",
            "http://localhost:8080/v1",
            "--model",
            "gpt-4o-mini",
            "--top-k",
            "5",
            "--collection",
            "other-collection",
        ]
    )

    assert args.question is None
    assert args.conversation_id == "c9"
    assert args.base_url == "http://localhost:8080/v1"
    assert args.model == "gpt-4o-mini"
    assert args.top_k == 5
    assert args.collection == "other-collection"


def test_parse_args_rejects_unknown_flag():
    with pytest.raises(SystemExit):
        ask_cli.parse_args(["--nope"])


def test_main_requires_a_question_or_conversation_id():
    out = io.StringIO()
    built = []

    code = ask_cli.main([], pipeline_factory=lambda args: built.append(args), output=out)

    assert code == 2
    assert built == []
    assert "provide --question" in out.getvalue()


def test_main_one_shot_prints_answer_evidences_and_verification():
    fake = FakePipeline()
    out = io.StringIO()
    captured: dict = {}

    def factory(args):
        captured.update(vars(args))
        return fake

    code = ask_cli.main(
        ["--question", "Bagaimana tata cara ibadah haji?", "--top-k", "3"],
        pipeline_factory=factory,
        output=out,
    )
    text = out.getvalue()

    assert code == 0
    assert captured["top_k"] == 3
    assert captured["question"] == "Bagaimana tata cara ibadah haji?"
    assert fake.calls[0][1] == "Bagaimana tata cara ibadah haji?"
    assert fake.calls[0][0].startswith("cli-oneshot-")
    assert "=== JAWABAN ===" in text
    assert "Ringkasan: Haji wajib bagi muslim yang mampu." in text
    assert "1. [EV-001] Haji diwajibkan sekali seumur hidup bagi yang mampu." in text
    assert "Kesimpulan: Kesimpulannya, haji wajib bagi yang mampu." in text
    assert "=== DALIL ===" in text
    assert "EV-001 — Fathul Qarib — Fathul Qarib, hal. 133" in text
    assert "=== VERIFIKASI ===" in text
    assert "status: passed" in text
    assert "confidence: high" in text
    assert "citation_violations: tidak ada" in text
    assert "unsupported_claims: tidak ada" in text
    assert "limitations: tidak ada" in text


def test_main_uses_explicit_conversation_id_for_one_shot():
    fake = FakePipeline()
    out = io.StringIO()

    code = ask_cli.main(
        ["--question", "Apa itu najis?", "--conversation-id", "c9"],
        pipeline_factory=lambda args: fake,
        output=out,
    )

    assert code == 0
    assert fake.calls == [("c9", "Apa itu najis?")]


def test_main_reports_refusal_limitations_in_verification_block():
    refusal = AnswerResult(
        conversation_id="c1",
        question="Apa hukum wudhu menurut Fathul Mu'in?",
        language="id",
        answer=StructuredAnswer(summary="Sumber tidak tersedia.", sections=[], conclusion="Sumber tidak tersedia."),
        evidences=[],
        confidence="low",
        limitations=["Sumber tidak tersedia."],
        verification=VerificationReport(
            status="passed", citation_violations=[], unsupported_claims=[]
        ),
    )
    out = io.StringIO()

    code = ask_cli.main(
        ["--question", "Apa hukum wudhu menurut Fathul Mu'in?"],
        pipeline_factory=lambda args: FakePipeline(answer_result=refusal),
        output=out,
    )
    text = out.getvalue()

    assert code == 0
    assert "Ringkasan: Sumber tidak tersedia." in text
    assert "(tidak ada bagian jawaban; lihat batasan di bawah)" in text
    assert "(tidak ada)" in text
    assert "confidence: low" in text
    assert "limitations: Sumber tidak tersedia." in text


def test_main_returns_one_when_pipeline_cannot_be_built():
    def factory(args):
        raise OSError("qdrant is down")

    out = io.StringIO()
    code = ask_cli.main(["--question", "Apa itu najis?"], pipeline_factory=factory, output=out)

    assert code == 1
    assert "cannot build pipeline" in out.getvalue()
    assert "qdrant is down" in out.getvalue()


def test_main_returns_one_on_llm_transport_error():
    fake = FakePipeline(error=LLMTransportError("OPENAI_API_KEY is not set"))
    out = io.StringIO()

    code = ask_cli.main(
        ["--question", "Apa itu najis?"],
        pipeline_factory=lambda args: fake,
        output=out,
    )

    assert code == 1
    assert "OPENAI_API_KEY is not set" in out.getvalue()


def test_main_prints_placeholder_when_answerer_is_inactive():
    fake = FakePipeline(answer_result=None)
    out = io.StringIO()

    code = ask_cli.main(
        ["--question", "Apa itu najis?"],
        pipeline_factory=lambda args: fake,
        output=out,
    )

    assert code == 0
    assert "(tidak ada jawaban: answerer tidak aktif)" in out.getvalue()
