from app.context.resolver import (
    KIND_ANAPHORIC,
    KIND_CONTEXT_SWITCH,
    KIND_EVIDENCE_REFERENCE,
    KIND_FIRST_TURN,
    KIND_STANDALONE,
    REFERENCE_AYAT,
    REFERENCE_GENERIC,
    REFERENCE_HADIS,
    ContextResolver,
)
from app.context.state import ConversationState, TurnRecord
from app.rag.query_analyzer import QueryAnalysis


def _state(active_topic="thaharah", last=("bukhari:book-4:row-6", "quran:5:6")):
    return ConversationState(
        conversation_id="c",
        active_topic=active_topic,
        last_evidence_ids=list(last),
        turns=[
            TurnRecord(
                turn_index=1,
                question="Bagaimana hukum air sedikit terkena najis?",
                standalone_question=None,
                resolution_kind="first_turn",
                reference_type=None,
                evidence_ids=list(last),
                topic=active_topic,
            )
        ],
    )


def _fiqh(topic, query="q"):
    return QueryAnalysis(intent="fiqh_question", topic=topic, source_preference=["quran", "bukhari"])


def _other():
    return QueryAnalysis(intent="other", topic=None)


def test_first_turn_when_state_has_no_turns():
    empty = ConversationState(conversation_id="c")
    outcome = ContextResolver().resolve("Apa itu najis?", empty, _other())
    assert outcome.resolution_kind == KIND_FIRST_TURN
    assert outcome.is_follow_up is False and outcome.resolved_evidence_ids == ()


def test_hadis_reference_filters_to_bukhari():
    outcome = ContextResolver().resolve("Hadis yang tadi maksudnya apa?", _state(), _other())
    assert outcome.resolution_kind == KIND_EVIDENCE_REFERENCE
    assert outcome.reference_type == REFERENCE_HADIS
    assert outcome.resolved_evidence_ids == ("bukhari:book-4:row-6",)
    assert outcome.is_follow_up is True and outcome.matched_cue == "hadis"


def test_ayat_reference_filters_to_quran():
    outcome = ContextResolver().resolve("Ayat yang tadi, tolong jelaskan!", _state(), _other())
    assert outcome.reference_type == REFERENCE_AYAT
    assert outcome.resolved_evidence_ids == ("quran:5:6",)


def test_generic_reference_keeps_all_ids():
    outcome = ContextResolver().resolve("Yang tadi itu apa?", _state(), _other())
    assert outcome.resolution_kind == KIND_EVIDENCE_REFERENCE
    assert outcome.reference_type == REFERENCE_GENERIC
    assert outcome.resolved_evidence_ids == ("bukhari:book-4:row-6", "quran:5:6")


def test_deictic_too_far_does_not_match():
    far = "Hadis yang " + "sangat panjang " * 6 + "tadi"
    outcome = ContextResolver().resolve(far, _state(), _other())
    assert outcome.resolution_kind != KIND_EVIDENCE_REFERENCE


def test_punctuation_boundary_stops_deictic_window():
    question = "Hadis yang tadi. Ayat yang tadi apa maksudnya?"
    outcome = ContextResolver().resolve(question, _state(), _other())
    assert outcome.reference_type == REFERENCE_HADIS


def test_deictic_substring_in_gitu_is_not_evidence_reference():
    outcome = ContextResolver().resolve("Ayat tentang sabar gitu apa ya?", _state(), _other())
    assert outcome.resolution_kind == KIND_STANDALONE
    assert outcome.is_follow_up is False


def test_deictic_substring_in_situasi_is_not_evidence_reference():
    outcome = ContextResolver().resolve("Hadis tentang niat situasi apa?", _state(), _other())
    assert outcome.resolution_kind == KIND_STANDALONE
    assert outcome.is_follow_up is False


def test_ayat_deictic_control_still_resolves():
    outcome = ContextResolver().resolve("Ayat yang tadi tolong jelaskan", _state(), _other())
    assert outcome.resolution_kind == KIND_EVIDENCE_REFERENCE
    assert outcome.reference_type == REFERENCE_AYAT
    assert outcome.matched_cue == "ayat"


def test_anaphoric_openers_id_and_en():
    resolver = ContextResolver()
    for question, cue in (
        ("Kalau airnya tidak berubah, bagaimana?", "kalau"),
        ("Bagaimana kalau airnya tidak berubah?", "bagaimana kalau"),
        ("Bagaimana dengan air yang tidak berubah?", "bagaimana dengan"),
        ("What if the water is not available?", "what if"),
        ("And if the water is not available?", "and if"),
        ("ماذا لو انقطع الماء؟", "ماذا لو"),
    ):
        outcome = resolver.resolve(question, _state(), _fiqh("thaharah"))
        assert outcome.resolution_kind == KIND_ANAPHORIC, question
        assert outcome.matched_cue == cue
        assert outcome.is_follow_up is True


def test_ellipsis_short_question_is_anaphoric():
    outcome = ContextResolver().resolve("Dan berapa lama?", _state(), _other())
    assert outcome.resolution_kind == KIND_ANAPHORIC


def test_context_switch_when_topic_changes():
    outcome = ContextResolver().resolve(
        "Bagaimana hukum jual beli dengan riba?", _state(), _fiqh("muamalah")
    )
    assert outcome.resolution_kind == KIND_CONTEXT_SWITCH
    assert outcome.is_follow_up is False


def test_standalone_when_topic_matches_or_unknown():
    resolver = ContextResolver()
    assert resolver.resolve("Apa saja rukun-rukun haji?", _state(), _fiqh("thaharah")).resolution_kind == KIND_STANDALONE
    assert resolver.resolve("Apa saja rukun-rukun haji?", _state("hajj"), _fiqh("hajj")).resolution_kind == KIND_STANDALONE
    assert resolver.resolve("Ceritakan sejarah nabi", _state(), _other()).resolution_kind == KIND_STANDALONE
