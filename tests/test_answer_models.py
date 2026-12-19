import pytest

from app.rag.answer_models import (
    AnswerResult,
    AnswerSection,
    AnswerValidationError,
    StructuredAnswer,
    VerificationReport,
    parse_structured_answer,
)
from app.rag.evidence import Evidence

VALID_PAYLOAD = {
    "summary": "Haji wajib bagi muslim yang mampu.",
    "sections": [
        {"text": "Rukun haji didahului ihram.", "evidence_ids": ["EV-001", "EV-002"]},
        {"text": "Wajib haji berbeda dari rukun.", "evidence_ids": ["EV-003"]},
    ],
    "conclusion": "Kesimpulannya, haji wajib sekali seumur hidup bagi yang mampu.",
}


def test_parse_valid_structured_answer():
    answer = parse_structured_answer(VALID_PAYLOAD)

    assert isinstance(answer, StructuredAnswer)
    assert answer.summary == VALID_PAYLOAD["summary"]
    assert answer.conclusion == VALID_PAYLOAD["conclusion"]
    assert all(isinstance(section, AnswerSection) for section in answer.sections)
    assert [section.text for section in answer.sections] == [
        "Rukun haji didahului ihram.",
        "Wajib haji berbeda dari rukun.",
    ]
    assert answer.sections[0].evidence_ids == ["EV-001", "EV-002"]
    assert answer.sections[1].evidence_ids == ["EV-003"]


def test_payload_must_be_an_object():
    with pytest.raises(AnswerValidationError):
        parse_structured_answer(["not", "an", "object"])


@pytest.mark.parametrize(
    "payload",
    [
        {"sections": [], "conclusion": "c"},
        {"summary": None, "sections": [], "conclusion": "c"},
        {"summary": 5, "sections": [], "conclusion": "c"},
    ],
    ids=["missing", "none", "not-a-string"],
)
def test_summary_must_be_a_string(payload):
    with pytest.raises(AnswerValidationError, match="summary"):
        parse_structured_answer(payload)


@pytest.mark.parametrize(
    "sections",
    [None, "not-a-list", {"0": {"text": "t", "evidence_ids": []}}],
    ids=["none", "string", "mapping"],
)
def test_sections_must_be_a_list(sections):
    with pytest.raises(AnswerValidationError, match="sections"):
        parse_structured_answer({**VALID_PAYLOAD, "sections": sections})


def test_missing_sections_raises():
    payload = {key: value for key, value in VALID_PAYLOAD.items() if key != "sections"}
    with pytest.raises(AnswerValidationError, match="sections"):
        parse_structured_answer(payload)


@pytest.mark.parametrize(
    "section",
    ["just-a-string", None, 5, ["text"]],
    ids=["string", "none", "number", "list"],
)
def test_section_must_be_an_object(section):
    with pytest.raises(AnswerValidationError, match="section"):
        parse_structured_answer({**VALID_PAYLOAD, "sections": [section]})


@pytest.mark.parametrize(
    "section",
    [
        {"evidence_ids": []},
        {"text": None, "evidence_ids": []},
        {"text": 5, "evidence_ids": []},
        {"text": "", "evidence_ids": []},
        {"text": "   ", "evidence_ids": []},
    ],
    ids=["missing", "none", "not-a-string", "empty", "whitespace"],
)
def test_section_text_must_be_a_non_empty_string(section):
    with pytest.raises(AnswerValidationError, match="text"):
        parse_structured_answer({**VALID_PAYLOAD, "sections": [section]})


@pytest.mark.parametrize(
    "section",
    [
        {"text": "Tanpa sitasi."},
        {"text": "Tanpa sitasi.", "evidence_ids": None},
        {"text": "Tanpa sitasi.", "evidence_ids": "EV-001"},
        {"text": "Tanpa sitasi.", "evidence_ids": {"EV-001": True}},
        {"text": "Tanpa sitasi.", "evidence_ids": 5},
    ],
    ids=["missing", "none", "string", "mapping", "number"],
)
def test_section_evidence_ids_must_be_a_list(section):
    with pytest.raises(AnswerValidationError, match="evidence_ids"):
        parse_structured_answer({**VALID_PAYLOAD, "sections": [section]})


@pytest.mark.parametrize(
    "evidence_ids",
    [[1], ["EV-001", None], [["EV-001"]]],
    ids=["number", "none", "nested-list"],
)
def test_section_evidence_ids_must_hold_strings(evidence_ids):
    with pytest.raises(AnswerValidationError, match="evidence_ids"):
        parse_structured_answer(
            {**VALID_PAYLOAD, "sections": [{"text": "Sitasi.", "evidence_ids": evidence_ids}]}
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"summary": "s", "sections": []},
        {"summary": "s", "sections": [], "conclusion": None},
        {"summary": "s", "sections": [], "conclusion": 5},
    ],
    ids=["missing", "none", "not-a-string"],
)
def test_conclusion_must_be_a_string(payload):
    with pytest.raises(AnswerValidationError, match="conclusion"):
        parse_structured_answer(payload)


def test_empty_sections_is_valid_for_insufficiency_answers():
    payload = {
        "summary": "Basis data belum memadai untuk menjawab pertanyaan ini.",
        "sections": [],
        "conclusion": "Jawaban tidak dapat diberikan tanpa dalil dari sumber yang tersedia.",
    }

    answer = parse_structured_answer(payload)

    assert answer.sections == []
    assert answer.summary == payload["summary"]


def _evidence(evidence_id: str) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        source_id="quran:2:183",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Baqarah[2]:183",
        arabic="يَا أَيُّهَا الَّذِينَ آمَنُوا",
        indonesian="Wahai orang-orang yang beriman",
        score=0.94,
        raw_locator={"file": "quran-uthmani-id.json"},
    )


def test_answer_result_assembles_with_evidence_instances():
    answer = parse_structured_answer(VALID_PAYLOAD)
    report = VerificationReport(status="passed", citation_violations=[], unsupported_claims=[])
    evidences = [_evidence("EV-001"), _evidence("EV-002")]

    result = AnswerResult(
        conversation_id="conv-42",
        question="Bagaimana tata cara ibadah haji?",
        language="id",
        answer=answer,
        evidences=evidences,
        confidence="high",
        limitations=[],
        verification=report,
    )

    assert result.conversation_id == "conv-42"
    assert result.language == "id"
    assert result.answer is answer
    assert all(isinstance(evidence, Evidence) for evidence in result.evidences)
    assert [evidence.evidence_id for evidence in result.evidences] == ["EV-001", "EV-002"]
    assert result.confidence == "high"
    assert result.limitations == []
    assert result.verification.status == "passed"
