"""Offline tests for ``scripts/evaluate_answers.py`` (W8 §5.4).

Every live dependency is injected: ``pipeline_factory`` replaces the Qdrant +
topics + ``ConversationPipeline`` wiring and ``answerer_factory`` replaces the
``AnswerPipeline`` built around ``OpenAICompatibleClient``. Nothing here touches
Qdrant, the network, an API key, or a model.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from types import SimpleNamespace

from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    StructuredAnswer,
    VerificationReport,
)
from app.rag.evidence import Evidence
from app.rag.llm import LLMTransportError
from scripts import evaluate_answers

# VERBATIM golden-set question strings (evaluation/questions.json) — never paraphrase.
Q01 = "Bagaimana tata cara berwudhu yang benar?"
Q03 = "How should one perform wudu (ablution) before prayer?"
Q27 = "Apa hukum wudhu menurut Fathul Mu'in?"
Q29 = "Apa hukum vaksinasi COVID-19 dalam Islam?"

QUESTIONS = [
    {
        "id": "Q01",
        "language": "id",
        "question": Q01,
        "expected": ["quran:5:6", "bukhari:book-4:row-6"],
        "grades": {"quran:5:6": 3},
        "expected_refusal": False,
    },
    {
        "id": "Q03",
        "language": "en",
        "question": Q03,
        "expected": ["quran:5:6"],
        "grades": {"quran:5:6": 3},
        "expected_refusal": False,
    },
    {
        "id": "Q27",
        "language": "id",
        "question": Q27,
        "expected": [],
        "grades": {},
        "expected_refusal": True,
    },
    {
        "id": "Q29",
        "language": "id",
        "question": Q29,
        "expected": [],
        "grades": {},
        "expected_refusal": False,
    },
]


def test_parse_args_defaults():
    args = evaluate_answers.parse_args([])

    assert args.ids is None
    assert args.limit is None
    assert args.languages is None
    assert args.skip_claim_verify is False
    assert args.no_gate is False
    assert args.resume is False
    assert args.store_dir is None
    assert args.out_dir == "evaluation/results/v2/week8"
    assert args.top_k == 10
    assert args.collection == "islamic-sources-v3-kitab"
    assert args.mode == "dense"
    assert args.base_url is None
    assert args.model is None
    assert args.questions == "evaluation/questions.json"


def test_select_rows_by_ids():
    rows = evaluate_answers.select_rows(QUESTIONS, ids="Q01,Q27")

    assert [row["id"] for row in rows] == ["Q01", "Q27"]
    assert rows[0]["question"] == Q01
    assert rows[1]["question"] == Q27


def test_select_rows_limit_takes_first_n_in_file_order():
    rows = evaluate_answers.select_rows(QUESTIONS, limit=2)

    assert [row["id"] for row in rows] == ["Q01", "Q03"]


def test_select_rows_languages_filter():
    rows = evaluate_answers.select_rows(QUESTIONS, languages="en")

    assert [row["id"] for row in rows] == ["Q03"]
    assert evaluate_answers.select_rows(QUESTIONS, languages="id,en") == QUESTIONS


def _answer(*, sections=None, status="passed", violations=(), confidence="high"):
    if sections is None:
        sections = [
            AnswerSection(text="Wudhu dimulai dengan niat.", evidence_ids=["EV-001"]),
        ]
    return AnswerResult(
        conversation_id="eval",
        question="q",
        language="id",
        answer=StructuredAnswer(summary="Ringkasan.", sections=list(sections), conclusion="Kesimpulan."),
        evidences=[],
        confidence=confidence,
        limitations=[],
        verification=VerificationReport(
            status=status,
            citation_violations=list(violations),
            unsupported_claims=[],
        ),
    )


def _turn(answer, hits=("quran:5:6", "bukhari:book-4:row-6"), elapsed_ms=12.5):
    return SimpleNamespace(
        answer=answer,
        hits=[SimpleNamespace(source_id=source_id) for source_id in hits],
        elapsed_ms=elapsed_ms,
    )


GOOD_TURN = _turn(_answer())
REFUSAL_TURN = _turn(_answer(sections=[]), hits=())


def _default_handler(conversation_id, question):
    if question == Q27:
        return REFUSAL_TURN
    return GOOD_TURN


class FakePipeline:
    def __init__(self, handler=None):
        self.handler = handler or _default_handler
        self.calls: list[tuple[str, str, str | None]] = []

    def ask(self, conversation_id, question, *, lang=None, sources=None):
        self.calls.append((conversation_id, question, lang))
        return self.handler(conversation_id, question)


def _questions_file(tmp_path) -> str:
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(QUESTIONS, ensure_ascii=False), encoding="utf-8")
    return str(path)


def _run(tmp_path, argv, pipeline=None, **kwargs):
    questions = kwargs.pop("questions", None) or _questions_file(tmp_path)
    out_dir = tmp_path / "out"
    pipeline = pipeline or FakePipeline()
    out = io.StringIO()
    code = evaluate_answers.main(
        [
            "--questions",
            questions,
            "--out-dir",
            str(out_dir),
            "--model",
            "fake-model",
            *argv,
        ],
        pipeline_factory=lambda args: pipeline,
        output=out,
        **kwargs,
    )
    return code, out_dir, pipeline, out.getvalue()


def _read_csv(path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def _answers_path(out_dir) -> Path:
    return out_dir / f"{evaluate_answers._slug('dense', 'fake-model')}-answers.csv"


def test_main_ids_writes_answers_csv_with_spec_columns(tmp_path):
    code, out_dir, pipeline, _ = _run(tmp_path, ["--ids", "Q01,Q27"])

    assert code == 0
    fieldnames, rows = _read_csv(_answers_path(out_dir))
    assert fieldnames == [
        "id",
        "language",
        "question",
        "expected_refusal",
        "actual_refusal",
        "sections_count",
        "citation_violation_count",
        "verification_status",
        "confidence",
        "claim_verification",
        "expected_count",
        "top10_hit_count",
        "recall_hit",
        "elapsed_ms",
        "error",
    ]
    assert [row["id"] for row in rows] == ["Q01", "Q27"]
    assert rows[0]["question"] == Q01
    assert rows[0]["language"] == "id"
    assert rows[0]["expected_refusal"] == "False"
    assert rows[0]["actual_refusal"] == "False"
    assert rows[0]["sections_count"] == "1"
    assert rows[0]["verification_status"] == "passed"
    assert rows[0]["confidence"] == "high"
    assert rows[0]["claim_verification"] == "checked"
    assert rows[0]["expected_count"] == "2"
    assert rows[0]["top10_hit_count"] == "2"
    assert rows[0]["recall_hit"] == "True"
    assert rows[0]["elapsed_ms"] == "12.5"
    assert rows[0]["error"] == ""
    assert rows[1]["question"] == Q27
    assert rows[1]["expected_refusal"] == "True"
    assert rows[1]["actual_refusal"] == "True"
    assert rows[1]["expected_count"] == "0"
    assert rows[1]["recall_hit"] == ""
    assert pipeline.calls == [("eval-Q01", Q01, "id"), ("eval-Q27", Q27, "id")]


def _summary_path(out_dir) -> Path:
    return out_dir / f"{evaluate_answers._slug('dense', 'fake-model')}-summary.csv"


def test_main_writes_summary_metrics_and_manifest(tmp_path):
    code, out_dir, _, _ = _run(tmp_path, ["--ids", "Q01,Q27"])

    assert code == 0
    fieldnames, rows = _read_csv(_summary_path(out_dir))
    assert fieldnames == ["name", "score", "ok", "total"]
    metrics = rows[:4]
    assert [row["name"] for row in metrics] == [
        "citation_correctness",
        "claim_support_rate",
        "refusal_correctness",
        "recall_at_10",
    ]
    assert (metrics[0]["score"], metrics[0]["ok"], metrics[0]["total"]) == ("1.000", "1", "1")
    assert (metrics[1]["score"], metrics[1]["ok"], metrics[1]["total"]) == ("1.000", "1", "1")
    assert (metrics[2]["score"], metrics[2]["ok"], metrics[2]["total"]) == ("1.000", "2", "2")
    assert (metrics[3]["score"], metrics[3]["ok"], metrics[3]["total"]) == ("1.000", "1", "1")

    manifest = {row["name"]: row["score"] for row in rows if row["name"].startswith("manifest.")}
    assert manifest["manifest.model"] == "fake-model"
    assert manifest["manifest.collection"] == "islamic-sources-v3-kitab"
    assert manifest["manifest.mode"] == "dense"
    assert manifest["manifest.top_k"] == "10"
    assert manifest["manifest.ids"] == "Q01,Q27"
    assert manifest["manifest.limit"] == ""
    assert manifest["manifest.languages"] == ""
    assert manifest["manifest.rows"] == "2"
    assert manifest["manifest.timestamp"].count("T") == 1
    assert manifest["manifest.timestamp"].endswith("+00:00")


def test_gate_lines_printed_with_values(tmp_path):
    code, _, _, text = _run(tmp_path, ["--ids", "Q01,Q27"])

    assert code == 0
    assert "[gate] PASS citation_correctness: 1.000 >= 0.95" in text
    assert "[gate] PASS claim_support_rate: 1.000 >= 0.75" in text
    assert "[gate] PASS refusal_correctness: 1.000 >= 0.90" in text
    assert "[gate] PASS recall_at_10: 1.000 >= 0.25" in text
    assert "FAIL" not in text


def _inconclusive_handler(conversation_id, question):
    if question == Q27:
        return REFUSAL_TURN
    return _turn(_answer(status="inconclusive"))


def test_main_exits_nonzero_when_a_gate_breaches(tmp_path):
    pipeline = FakePipeline(handler=_inconclusive_handler)

    code, _, _, text = _run(tmp_path, ["--ids", "Q01,Q27"], pipeline=pipeline)

    assert code == 1
    assert "[gate] PASS citation_correctness: 1.000 >= 0.95" in text
    assert "[gate] FAIL claim_support_rate: 0.000 < 0.75" in text
    assert "[gate] PASS refusal_correctness: 1.000 >= 0.90" in text


def test_no_gate_exits_zero_despite_breach(tmp_path):
    pipeline = FakePipeline(handler=_inconclusive_handler)

    code, _, _, text = _run(tmp_path, ["--ids", "Q01,Q27", "--no-gate"], pipeline=pipeline)

    assert code == 0
    assert "[gate] skipped (--no-gate)" in text
    assert "FAIL" not in text


def _failing_handler(conversation_id, question):
    if question == Q03:
        raise LLMTransportError("ollama timed out")
    if question == Q27:
        return REFUSAL_TURN
    return GOOD_TURN


def test_error_row_recorded_and_run_continues(tmp_path):
    pipeline = FakePipeline(handler=_failing_handler)

    code, out_dir, _, text = _run(tmp_path, ["--ids", "Q01,Q03,Q27"], pipeline=pipeline)

    _, rows = _read_csv(_answers_path(out_dir))
    assert [row["id"] for row in rows] == ["Q01", "Q03", "Q27"]
    assert rows[1]["error"] == "ollama timed out"
    assert rows[1]["verification_status"] == ""
    assert rows[1]["sections_count"] == ""
    assert rows[1]["actual_refusal"] == ""
    assert rows[2]["error"] == ""
    assert "[eval] Q03 ERROR: ollama timed out" in text

    _, summary_rows = _read_csv(_summary_path(out_dir))
    assert summary_rows[2]["name"] == "refusal_correctness"
    assert summary_rows[2]["total"] == "2"
    assert code == 1


def test_no_gate_exits_zero_despite_error_row(tmp_path):
    pipeline = FakePipeline(handler=_failing_handler)

    code, _, _, _ = _run(tmp_path, ["--ids", "Q01,Q03,Q27", "--no-gate"], pipeline=pipeline)

    assert code == 0


def test_resume_skips_ids_already_in_the_csv(tmp_path):
    first_code, out_dir, _, _ = _run(tmp_path, ["--ids", "Q01"])
    assert first_code == 0
    path = _answers_path(out_dir)
    assert [row["id"] for row in _read_csv(path)[1]] == ["Q01"]

    pipeline = FakePipeline()
    code, _, _, text = _run(tmp_path, ["--ids", "Q01,Q27", "--resume"], pipeline=pipeline)

    assert code == 0
    assert pipeline.calls == [("eval-Q27", Q27, "id")]
    assert "[eval] resume: skipping 1 completed id(s)" in text
    _, rows = _read_csv(path)
    assert [row["id"] for row in rows] == ["Q01", "Q27"]
    assert rows[0]["question"] == Q01


def test_resume_retries_rows_that_errored(tmp_path):
    failing = FakePipeline(handler=_failing_handler)
    first_code, out_dir, _, _ = _run(tmp_path, ["--ids", "Q03", "--no-gate"], pipeline=failing)
    assert first_code == 0
    path = _answers_path(out_dir)
    assert _read_csv(path)[1][0]["error"] == "ollama timed out"

    pipeline = FakePipeline()
    code, _, _, _ = _run(tmp_path, ["--ids", "Q03", "--resume"], pipeline=pipeline)

    assert code == 0
    assert pipeline.calls == [("eval-Q03", Q03, "en")]
    _, rows = _read_csv(path)
    assert len(rows) == 1
    assert rows[0]["error"] == ""
    assert rows[0]["verification_status"] == "passed"


class CountingClient:
    """Minimal LLMClient double: returns one canned structured answer."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    def complete(self, messages, *, temperature=None, response_format=None):
        self.calls += 1
        return self.reply


def test_skipped_claim_verifier_returns_uncertain():
    verdict, claims = evaluate_answers.SkippedClaimVerifier().verify(Q01, [], _answer())

    assert verdict == "uncertain"
    assert claims == []


def test_skipped_claim_verifier_costs_one_llm_call_and_passes_verification():
    client = CountingClient(
        json.dumps(
            {
                "summary": "Wudhu dimulai dengan niat.",
                "sections": [{"text": "Niat adalah awal wudhu.", "evidence_ids": ["EV-001"]}],
                "conclusion": "Wudhu diawali niat.",
            }
        )
    )
    from app.rag.capability import SourceCapabilities
    from app.rag.pipeline import AnswerPipeline

    pipeline = AnswerPipeline(
        client,
        SourceCapabilities({"fathul_qarib"}),
        verifier=evaluate_answers.SkippedClaimVerifier(),
    )
    evidence = Evidence(
        evidence_id="EV-001",
        source_id="kitab:fathul-qorib-terjemah:page-pdf-0012",
        source_type="kitab",
        source_name="Fathul Qarib",
        reference="Fathul Qarib, hal. 12",
        arabic="",
        indonesian="Wudhu dimulai dengan niat.",
        score=0.9,
    )

    result = pipeline.answer(Q01, [evidence], language="id", conversation_id="eval-Q01")

    assert client.calls == 1
    # The stub verdict is "uncertain": the pipeline records status "passed" with
    # confidence "medium", so --skip-claim-verify runs must be read alongside the
    # claim_verification=skipped column — the metric is inflated by design.
    assert result.verification.status == "passed"
    assert result.confidence == "medium"
    assert result.verification.unsupported_claims == []


def test_skip_claim_verify_marks_rows_skipped(tmp_path):
    code, out_dir, _, _ = _run(tmp_path, ["--ids", "Q01,Q27", "--skip-claim-verify"])

    assert code == 0
    _, rows = _read_csv(_answers_path(out_dir))
    assert [row["claim_verification"] for row in rows] == ["skipped", "skipped"]
    _, summary_rows = _read_csv(_summary_path(out_dir))
    manifest = {
        row["name"]: row["score"] for row in summary_rows if row["name"].startswith("manifest.")
    }
    assert manifest["manifest.skip_claim_verify"] == "True"


def test_main_uses_a_fresh_temp_store_unless_store_dir_is_given(tmp_path):
    stores: list[str] = []

    def factory(args):
        stores.append(args.store_dir_resolved)
        return FakePipeline()

    questions = _questions_file(tmp_path)
    code = evaluate_answers.main(
        [
            "--questions",
            questions,
            "--out-dir",
            str(tmp_path / "out"),
            "--ids",
            "Q01",
            "--no-gate",
            "--model",
            "fake-model",
        ],
        pipeline_factory=factory,
        output=io.StringIO(),
    )
    explicit = tmp_path / "convos"
    second = evaluate_answers.main(
        [
            "--questions",
            questions,
            "--out-dir",
            str(tmp_path / "out"),
            "--ids",
            "Q01",
            "--no-gate",
            "--store-dir",
            str(explicit),
            "--model",
            "fake-model",
        ],
        pipeline_factory=factory,
        output=io.StringIO(),
    )

    assert (code, second) == (0, 0)
    assert "eval-answers-" in Path(stores[0]).name
    assert Path(stores[0]).is_dir()
    assert stores[1] == str(explicit)


def test_main_applies_language_and_limit_filters(tmp_path):
    code, out_dir, pipeline, _ = _run(tmp_path, ["--languages", "en", "--limit", "1"])

    assert code == 0
    assert pipeline.calls == [("eval-Q03", Q03, "en")]
    _, rows = _read_csv(_answers_path(out_dir))
    assert [row["id"] for row in rows] == ["Q03"]
    _, summary_rows = _read_csv(_summary_path(out_dir))
    manifest = {
        row["name"]: row["score"] for row in summary_rows if row["name"].startswith("manifest.")
    }
    assert manifest["manifest.languages"] == "en"
    assert manifest["manifest.limit"] == "1"
    assert manifest["manifest.ids"] == ""


def test_build_answerer_uses_the_skip_verifier_when_requested():
    plain = evaluate_answers.build_answerer(evaluate_answers.parse_args([]))
    skipped = evaluate_answers.build_answerer(
        evaluate_answers.parse_args(["--skip-claim-verify", "--model", "m1"])
    )

    assert isinstance(plain._verifier, evaluate_answers.SkippedClaimVerifier) is False
    assert type(plain._verifier).__name__ == "ClaimVerifier"
    assert isinstance(skipped._verifier, evaluate_answers.SkippedClaimVerifier)


def test_build_pipeline_wires_collection_mode_top_k_and_answerer(tmp_path, monkeypatch):
    captured: dict = {}
    monkeypatch.setattr(evaluate_answers, "QdrantClient", lambda url, timeout: "client")
    monkeypatch.setattr(evaluate_answers, "load_registry", lambda config, root: "registry")
    monkeypatch.setattr(evaluate_answers, "build_detector", lambda resolved: "detector")

    def fake_build_retriever(client, collection, mode, detector):
        captured.update(client=client, collection=collection, mode=mode, detector=detector)
        return "retriever"

    monkeypatch.setattr(evaluate_answers, "build_retriever", fake_build_retriever)
    args = evaluate_answers.parse_args(
        ["--collection", "c9", "--mode", "dense+sparse", "--top-k", "7"]
    )
    args.store_dir_resolved = str(tmp_path)

    pipeline = evaluate_answers.build_pipeline(args, answerer_factory=lambda _args: None)

    assert captured == {
        "client": "client",
        "collection": "c9",
        "mode": "dense+sparse",
        "detector": "detector",
    }
    assert pipeline._top_k == 7
    assert pipeline._answerer is None


class InertPipeline:
    """A pipeline whose answerer never ran (``turn.answer is None``)."""

    def ask(self, conversation_id, question, *, lang=None, sources=None):
        return SimpleNamespace(answer=None, hits=[], elapsed_ms=1.0)


def test_row_without_an_answer_is_recorded_as_an_error(tmp_path):
    code, out_dir, _, text = _run(tmp_path, ["--ids", "Q01"], pipeline=InertPipeline())

    _, rows = _read_csv(_answers_path(out_dir))
    assert rows[0]["error"] == "no answer produced (answerer inactive)"
    assert "[eval] Q01 ERROR: no answer produced (answerer inactive)" in text
    assert code == 1


def test_answers_csv_is_flushed_row_by_row(tmp_path):
    out_dir = tmp_path / "out"
    seen: list[int | None] = []

    def handler(conversation_id, question):
        path = _answers_path(out_dir)
        seen.append(len(_read_csv(path)[1]) if path.exists() else None)
        return _default_handler(conversation_id, question)

    code, _, _, _ = _run(tmp_path, ["--ids", "Q01,Q27"], pipeline=FakePipeline(handler=handler))

    assert code == 0
    # Q27's row starts with Q01 already on disk: a killed hours-long run is resumable.
    assert seen == [None, 1]
