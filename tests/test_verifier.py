import json

from app.rag.answer_models import AnswerSection, StructuredAnswer
from app.rag.evidence import Evidence


class FakeLLMClient:
    """Sequential canned responses; an Exception instance is raised instead."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def complete(self, messages, *, temperature=0.0, response_format=None):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "response_format": response_format,
            }
        )
        if not self.responses:
            raise AssertionError("FakeLLMClient ran out of canned responses")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


QUESTION = "Bagaimana tata cara ibadah haji menurut kitab Fathul Qarib?"

EVIDENCES = [
    Evidence(
        evidence_id="EV-001",
        source_id="fathul_qarib:haji",
        source_type="kitab",
        source_name="Fathul Qarib",
        reference="Fathul Qarib, Bab Haji, hlm. 12",
        arabic="وَالْحَجُّ",
        indonesian="Haji adalah menyengaja Baitullah untuk menunaikan ibadah.",
        score=0.91,
        raw_locator={"file": "fathul-qarib.pdf", "page": 12},
    ),
    Evidence(
        evidence_id="EV-002",
        source_id="quran:2:196",
        source_type="quran",
        source_name="Al-Quran",
        reference="QS. Al-Baqarah[2]:196",
        arabic="وَأَتِمُّوا الْحَجَّ وَالْعُمْرَةَ لِلَّهِ",
        indonesian="Sempurnakanlah haji dan umrah karena Allah.",
        score=0.88,
        raw_locator={"file": "quran-uthmani-id.json"},
    ),
]

ANSWER = StructuredAnswer(
    summary="Haji adalah ibadah menyengaja Baitullah.",
    sections=[
        AnswerSection(
            text="Haji berarti menyengaja Baitullah untuk beribadah.",
            evidence_ids=["EV-001"],
        )
    ],
    conclusion="Haji wajib bagi yang mampu.",
)


def test_supported_verdict_is_parsed():
    client = FakeLLMClient(
        json.dumps({"verdict": "supported", "unsupported_claims": []})
    )
    from app.rag.verifier import ClaimVerifier

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert verdict == "supported"
    assert unsupported == []
    call = client.calls[0]
    assert call["temperature"] == 0.0
    assert call["response_format"] == {"type": "json_object"}


def test_unsupported_verdict_returns_its_claims():
    claims = [
        "Haji hanya wajib bagi laki-laki.",
        "Kitab Fathul Qarib menyebut syarat haji ada tujuh.",
    ]
    client = FakeLLMClient(
        json.dumps({"verdict": "unsupported", "unsupported_claims": claims})
    )
    from app.rag.verifier import ClaimVerifier

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert verdict == "unsupported"
    assert unsupported == claims


def test_uncertain_verdict_is_parsed():
    client = FakeLLMClient(
        json.dumps({"verdict": "uncertain", "unsupported_claims": []})
    )
    from app.rag.verifier import ClaimVerifier

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert verdict == "uncertain"
    assert unsupported == []


def test_malformed_response_is_retried_once():
    client = FakeLLMClient(
        "not json at all",
        json.dumps({"verdict": "supported", "unsupported_claims": []}),
    )
    from app.rag.verifier import ClaimVerifier

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert (verdict, unsupported) == ("supported", [])
    assert len(client.calls) == 2


def test_malformed_twice_returns_inconclusive():
    client = FakeLLMClient("not json", json.dumps({"verdict": "maybe"}))
    from app.rag.verifier import ClaimVerifier

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert (verdict, unsupported) == ("inconclusive", [])
    assert len(client.calls) == 2


def test_transport_error_returns_inconclusive():
    from app.rag.llm import LLMTransportError
    from app.rag.verifier import ClaimVerifier

    client = FakeLLMClient(LLMTransportError("endpoint unreachable"))

    verdict, unsupported = ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    assert (verdict, unsupported) == ("inconclusive", [])
    assert len(client.calls) == 1


def test_prompt_carries_the_225_rule():
    from app.rag.verifier import ClaimVerifier

    client = FakeLLMClient(
        json.dumps({"verdict": "supported", "unsupported_claims": []})
    )
    ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    messages = client.calls[0]["messages"]
    prompt = "\n".join(message["content"] for message in messages).lower()
    assert "never infer from the absence of retrieval results" in prompt


def test_prompt_carries_question_evidence_pack_and_answer():
    from app.rag.verifier import ClaimVerifier

    client = FakeLLMClient(
        json.dumps({"verdict": "supported", "unsupported_claims": []})
    )
    ClaimVerifier(client).verify(QUESTION, EVIDENCES, ANSWER)

    prompt = "\n".join(
        message["content"] for message in client.calls[0]["messages"]
    )
    assert QUESTION in prompt
    for evidence in EVIDENCES:
        assert evidence.evidence_id in prompt
        assert evidence.source_name in prompt
        assert evidence.reference in prompt
        assert evidence.indonesian in prompt
    assert ANSWER.summary in prompt
    assert ANSWER.sections[0].text in prompt
    assert "EV-001" in prompt  # section citation ids
    assert ANSWER.conclusion in prompt
