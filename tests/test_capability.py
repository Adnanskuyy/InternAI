import json

from app.rag.capability import CapabilityDecision, SourceCapabilities


def _decision(question: str) -> CapabilityDecision:
    return SourceCapabilities.from_config().decide(question)


def test_q27_disabled_kitab_only_refuses():
    decision = _decision("Apa hukum wudhu menurut Fathul Mu'in?")
    assert decision.refusal is True
    assert decision.missing_sources == ["Fathul Mu'in"]
    assert decision.reason


def test_q27_reason_names_source_and_is_indonesian():
    decision = _decision("Apa hukum wudhu menurut Fathul Mu'in?")
    assert decision.reason == (
        "Sumber yang dimaksud belum tersedia di basis data saat ini: Fathul Mu'in. "
        "Jawaban tidak dapat diberikan tanpa dalil dari sumber tersebut."
    )


def test_q28_partial_mention_does_not_refuse():
    decision = _decision(
        "Bagaimana tata cara ibadah haji menurut kitab Fathul Qarib dan Fathul Mu'in?"
    )
    assert decision.refusal is False
    assert decision.missing_sources == ["Fathul Mu'in"]
    assert decision.reason is None


def test_q26_enabled_kitab_passthrough():
    decision = _decision("Bagaimana pendapat kitab Fathul Qarib tentang najis?")
    assert decision.refusal is False
    assert decision.missing_sources == []
    assert decision.reason is None


def test_question_without_kitab_passthrough():
    decision = _decision("Bagaimana tata cara berwudhu yang benar?")
    assert decision.refusal is False
    assert decision.missing_sources == []
    assert decision.reason is None


def test_uppercase_alias_matches():
    decision = _decision("Apa hukum wudhu menurut FATHUL QARIB?")
    assert decision.refusal is False
    assert decision.missing_sources == []


def test_curly_apostrophe_alias_matches():
    decision = _decision("Apa hukum wudhu menurut Fathul Mu\u2019in?")
    assert decision.refusal is True
    assert decision.missing_sources == ["Fathul Mu'in"]


def test_source_absent_from_config_is_unavailable(tmp_path):
    config = tmp_path / "sources.json"
    config.write_text(
        json.dumps(
            {
                "sources": [
                    {"id": "fathul_qarib", "type": "kitab", "enabled": True},
                ]
            }
        ),
        encoding="utf-8",
    )
    caps = SourceCapabilities.from_config(config)
    decision = caps.decide("Apa hukum wudhu menurut Fathul Mu'in?")
    assert decision.refusal is True
    assert decision.missing_sources == ["Fathul Mu'in"]
    assert caps.decide("Bagaimana pendapat kitab Fathul Qarib tentang najis?").refusal is False
