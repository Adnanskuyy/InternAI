from app.rag.answer_models import AnswerSection, StructuredAnswer
from app.rag.citation import CitationValidator
from app.rag.evidence import Evidence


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


def _answer(sections: list[AnswerSection]) -> StructuredAnswer:
    return StructuredAnswer(
        summary="Haji wajib bagi muslim yang mampu.",
        sections=sections,
        conclusion="Kesimpulannya, haji wajib sekali seumur hidup bagi yang mampu.",
    )


def test_clean_answer_has_no_violations():
    answer = _answer(
        [
            AnswerSection(text="Rukun haji didahului ihram.", evidence_ids=["EV-001"]),
            AnswerSection(text="Wajib haji berbeda dari rukun.", evidence_ids=["EV-002"]),
        ]
    )

    violations = CitationValidator().validate(answer, [_evidence("EV-001"), _evidence("EV-002")])

    assert violations == []


def test_duplicate_valid_evidence_id_is_not_a_violation():
    answer = _answer(
        [
            AnswerSection(
                text="Rukun haji didahului ihram.",
                evidence_ids=["EV-001", "EV-001", "EV-002"],
            ),
            AnswerSection(text="Wajib haji berbeda dari rukun.", evidence_ids=["EV-002", "EV-002"]),
        ]
    )

    violations = CitationValidator().validate(answer, [_evidence("EV-001"), _evidence("EV-002")])

    assert violations == []


def test_both_violation_kinds_are_reported():
    answer = _answer(
        [
            AnswerSection(text="Rukun haji didahului ihram.", evidence_ids=["EV-001", "EV-999"]),
            AnswerSection(text="Wajib haji berbeda dari rukun.", evidence_ids=[]),
        ]
    )

    violations = CitationValidator().validate(answer, [_evidence("EV-001")])

    assert len(violations) == 2
    assert any("EV-999" in violation for violation in violations)
    assert any("Section 2" in violation for violation in violations)


def test_section_without_citations_is_flagged():
    answer = _answer(
        [
            AnswerSection(text="Rukun haji didahului ihram.", evidence_ids=["EV-001"]),
            AnswerSection(text="Wajib haji berbeda dari rukun.", evidence_ids=[]),
        ]
    )

    violations = CitationValidator().validate(answer, [_evidence("EV-001")])

    assert len(violations) == 1
    assert "Section 2" in violations[0]


def test_unknown_evidence_id_is_flagged():
    answer = _answer(
        [AnswerSection(text="Rukun haji didahului ihram.", evidence_ids=["EV-001", "EV-404"])]
    )

    violations = CitationValidator().validate(answer, [_evidence("EV-001")])

    assert len(violations) == 1
    assert "EV-404" in violations[0]
    assert "Section 1" in violations[0]
