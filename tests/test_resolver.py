from app.context.classifier import LexiconClassifier
from app.context.resolver import ContextResolver
from app.context.state import ConversationState, TurnRecord

_CLASSIFIER = LexiconClassifier()


def _state(**kwargs) -> ConversationState:
    state = ConversationState(conversation_id="c", **kwargs)
    return state


def _with_turn(state: ConversationState, language: str = "id") -> ConversationState:
    state.turns.append(
        TurnRecord(turn_index=0, raw_question="x", language=language, detected_follow_up=False)
    )
    return state


def test_first_turn():
    r = ContextResolver().resolve("Bagaimana tata cara berwudhu?", _state())
    assert r.resolution_kind == "first_turn"
    assert r.is_follow_up is False


def test_anaphoric_kalau_condition_extracted():
    state = _with_turn(_state(active_topic="thaharah"))
    r = ContextResolver().resolve("Kalau tidak berubah warna dan baunya?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.is_follow_up is True
    assert r.condition == "tidak berubah warna dan baunya"


def test_anaphoric_english_what_if():
    state = _with_turn(_state(), language="en")
    r = ContextResolver().resolve("What if the water is not available?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.condition == "the water is not available"


def test_anaphoric_arabic():
    state = _with_turn(_state(), language="ar")
    r = ContextResolver().resolve("ماذا لو انقطع الماء؟", state)
    assert r.resolution_kind == "anaphoric"
    assert r.condition == "انقطع الماء"


def test_evidence_reference_hadis_filters_bukhari():
    state = _with_turn(_state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]))
    r = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.evidence_reference.source_type == "hadis"
    assert r.resolved_evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_ayat_filters_quran():
    state = _with_turn(_state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]))
    r = ContextResolver().resolve("Ayat yang tadi apa bunyinya?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.resolved_evidence_ids == ["quran:5:6"]


def test_evidence_reference_english():
    state = _with_turn(
        _state(last_evidence_ids=["quran:5:6", "bukhari:book-4:row-6"]), language="en"
    )
    r = ContextResolver().resolve("What does the hadith you mentioned mean?", state)
    assert r.resolution_kind == "evidence_reference"
    assert r.evidence_reference.source_type == "hadis"
    assert r.resolved_evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_without_prior_evidence_falls_through():
    state = _with_turn(_state(last_evidence_ids=[]))
    classification = _CLASSIFIER.classify("Hadis yang tadi maksudnya apa?")
    r = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", state, classification=classification)
    assert r.resolution_kind == "standalone"


def test_ellipsis_short_fragment():
    state = _with_turn(_state())
    r = ContextResolver().resolve("Artinya?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.is_follow_up is True


def test_ellipsis_resolves_anaphoric_with_condition_none():
    state = _with_turn(_state())
    r = ContextResolver().resolve("Artinya?", state)
    assert r.resolution_kind == "anaphoric"
    assert r.is_follow_up is True
    assert r.condition is None


def test_context_switch():
    state = _with_turn(_state(active_topic="zakat"))
    classification = _CLASSIFIER.classify("Bagaimana hukum riba dalam Islam?", previous_topic="zakat")
    r = ContextResolver().resolve("Bagaimana hukum riba dalam Islam?", state, classification=classification)
    assert r.resolution_kind == "context_switch"
    assert r.is_follow_up is False


def test_standalone_same_topic():
    state = _with_turn(_state(active_topic="haji"))
    classification = _CLASSIFIER.classify("Apa saja rukun-rukun haji?", previous_topic="haji")
    r = ContextResolver().resolve("Apa saja rukun-rukun haji?", state, classification=classification)
    assert r.resolution_kind == "standalone"


def test_resolver_is_pure():
    state = _with_turn(_state(active_topic="thaharah", last_evidence_ids=["quran:5:6"]))
    before = state.model_dump_json()
    ContextResolver().resolve("Kalau tidak berubah?", state)
    assert state.model_dump_json() == before
