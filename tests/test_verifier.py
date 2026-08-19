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


def test_verifier_malformed_unsupported_claims_inconclusive():
    llm = ScriptedLLM([_verdict(verdict="supported", unsupported_claims=None)] * 2)
    report = ClaimVerifier(llm).verify("q", _evidence(), _answer())
    assert report.status == "inconclusive"


def test_verifier_non_string_unsupported_claims_inconclusive():
    llm = ScriptedLLM([_verdict(verdict="supported", unsupported_claims=[123])] * 2)
    report = ClaimVerifier(llm).verify("q", _evidence(), _answer())
    assert report.status == "inconclusive"
