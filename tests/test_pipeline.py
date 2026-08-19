import json

from app.context.pipeline import ConversationPipeline
from app.retrieval.retriever import RetrievalHit

QURAN_PAYLOAD = {
    "source_key": "quran_id",
    "source_id": "quran:5:6",
    "source_type": "quran",
    "source_name": "Al-Quran",
    "reference": "QS. Al-Ma'idah [5]:6",
    "arabic": "يَا أَيُّهَا",
    "indonesian": "Wahai orang-orang yang beriman",
    "english": None,
    "search_text": "x",
    "metadata": {"surah_id": 5},
    "raw_locator": {"file": "quran-uthmani-id.json", "surah_id": 5, "verse_id": 6},
}

BUKHARI_PAYLOAD = {
    "source_key": "bukhari",
    "source_id": "bukhari:book-4:row-6",
    "source_type": "hadith",
    "source_name": "Sahih al-Bukhari",
    "reference": "Sahih al-Bukhari 4",
    "arabic": "حَدَّثَنَا",
    "indonesian": "Telah menceritakan",
    "english": "Narrated",
    "search_text": "x",
    "metadata": {"primary_reference": ["4"]},
    "raw_locator": {"file": "bukhari_4.json", "row_no": 6},
}


def _hit(source_key: str, source_id: str) -> RetrievalHit:
    return RetrievalHit(
        rank=1,
        score=0.9,
        source_key=source_key,
        source_id=source_id,
        source_type="quran" if source_key.startswith("quran") else "hadith",
        source_name="n",
        reference="r",
        arabic="a",
        indonesian="i",
        english=None,
        metadata={},
        raw_locator={},
    )


class _FakeStore:
    def __init__(self):
        self.states = {}

    def load(self, conversation_id):
        return self.states.get(conversation_id)

    def save(self, state):
        self.states[state.conversation_id] = state.model_copy(deep=True)

    def list_conversations(self):
        return list(self.states)

    def delete(self, conversation_id):
        self.states.pop(conversation_id, None)


class _Point:
    def __init__(self, payload):
        self.payload = payload


class _FakeClient:
    def __init__(self, points_by_id):
        self.points_by_id = points_by_id

    def scroll(self, collection_name=None, limit=None, with_payload=None, scroll_filter=None):
        cond = scroll_filter.must[0]
        return [p for p in self.points_by_id.get(cond.match.value, [])], None


class _FakeRetriever:
    def __init__(self, hits_by_query, client=None, collection="c"):
        self.hits_by_query = hits_by_query
        self.queries = []
        self.client = client or _FakeClient({})
        self.collection = collection

    def search(self, query, *, top_k=10):
        self.queries.append(query)
        return self.hits_by_query.get(query, [])


def _pipeline(retriever, store=None):
    return ConversationPipeline(store=store or _FakeStore(), retriever=retriever)


def test_first_turn_retrieves_and_persists():
    hits = [_hit("quran_id", "quran:5:6"), _hit("bukhari", "bukhari:book-4:row-6")]
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": hits})
    store = _FakeStore()
    result = _pipeline(retriever, store).ask("conv-01", "Bagaimana tata cara wudhu?")
    assert result.resolution_kind == "first_turn"
    assert result.detected_follow_up is False
    assert result.standalone_question is None
    assert result.evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    state = store.load("conv-01")
    assert state.active_topic == "thaharah"
    assert state.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    assert state.active_sources == ["bukhari", "quran_id"]
    assert len(state.turns) == 1
    assert state.turns[0].classification["topic"] == "thaharah"


def test_anaphoric_turn_uses_standalone_query():
    hits = [_hit("quran_id", "quran:5:6")]
    retriever = _FakeRetriever(
        {
            "Bagaimana tata cara wudhu?": hits,
            "Bagaimana tata cara wudhu apabila lupa urutan?": hits,
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Kalau lupa urutan?")
    assert result.resolution_kind == "anaphoric"
    assert result.detected_follow_up is True
    assert result.standalone_question == "Bagaimana tata cara wudhu apabila lupa urutan?"
    assert retriever.queries == [
        "Bagaimana tata cara wudhu?",
        "Bagaimana tata cara wudhu apabila lupa urutan?",
    ]


def test_ellipsis_turn_uses_prev_stem_pass_through_query():
    hits = [_hit("quran_id", "quran:5:6")]
    retriever = _FakeRetriever(
        {
            "Bagaimana tata cara wudhu?": hits,
            "Bagaimana tata cara wudhu": hits,
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Artinya?")
    assert result.resolution_kind == "anaphoric"
    assert result.detected_follow_up is True
    assert result.standalone_question == "Bagaimana tata cara wudhu"
    assert retriever.queries == [
        "Bagaimana tata cara wudhu?",
        "Bagaimana tata cara wudhu",
    ]


def test_evidence_reference_skips_search_and_refetches():
    client = _FakeClient({"bukhari:book-4:row-6": [_Point(BUKHARI_PAYLOAD)]})
    retriever = _FakeRetriever(
        {"Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6"), _hit("bukhari", "bukhari:book-4:row-6")]},
        client=client,
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Hadis yang tadi maksudnya apa?")
    assert result.resolution_kind == "evidence_reference"
    assert result.resolved_evidence_ids == ["bukhari:book-4:row-6"]
    assert result.evidence_ids == ["bukhari:book-4:row-6"]
    assert result.hits[0].source_id == "bukhari:book-4:row-6"
    assert retriever.queries == ["Bagaimana tata cara wudhu?"]
    state = store.load("conv-01")
    assert state.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]
    assert state.turns[-1].evidence_ids == ["bukhari:book-4:row-6"]


def test_evidence_reference_turn_preserves_topic():
    client = _FakeClient({"bukhari:book-4:row-6": [_Point(BUKHARI_PAYLOAD)]})
    retriever = _FakeRetriever(
        {"Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6"), _hit("bukhari", "bukhari:book-4:row-6")]},
        client=client,
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    result = pipeline.ask("conv-01", "Hadis yang tadi maksudnya apa untuk puasa?")
    assert result.resolution_kind == "evidence_reference"
    state = store.load("conv-01")
    assert state.active_topic == "thaharah"
    assert state.active_issue == "wudhu"
    assert state.last_evidence_ids == ["quran:5:6", "bukhari:book-4:row-6"]


def test_missing_evidence_id_dropped():
    retriever = _FakeRetriever(
        {"x": [_hit("quran_id", "quran:5:6")]}, client=_FakeClient({})
    )
    pipeline = _pipeline(retriever)
    pipeline.ask("c", "x")
    result = pipeline.ask("c", "Ayat yang tadi apa bunyinya?")
    assert result.resolution_kind == "evidence_reference"
    assert result.resolved_evidence_ids == ["quran:5:6"]
    assert result.evidence_ids == []
    assert result.hits == []


def test_context_switch_replaces_topic():
    retriever = _FakeRetriever(
        {
            "Siapa golongan yang berhak menerima zakat?": [_hit("quran_id", "quran:9:60")],
            "Bagaimana hukum riba dalam Islam?": [_hit("quran_id", "quran:2:275")],
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-05", "Siapa golongan yang berhak menerima zakat?")
    result = pipeline.ask("conv-05", "Bagaimana hukum riba dalam Islam?")
    assert result.resolution_kind == "context_switch"
    state = store.load("conv-05")
    assert state.active_topic == "muamalah"
    assert state.last_evidence_ids == ["quran:2:275"]


def test_anaphoric_turn_inherits_topic():
    retriever = _FakeRetriever(
        {
            "Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6")],
            "Bagaimana tata cara wudhu apabila lupa urutan?": [_hit("quran_id", "quran:5:6")],
        }
    )
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    pipeline.ask("conv-01", "Kalau lupa urutan?")
    state = store.load("conv-01")
    assert state.active_topic == "thaharah"
    assert state.active_issue == "wudhu"


def test_unknown_conversation_starts_fresh():
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": []})
    result = _pipeline(retriever).ask("brand-new", "Bagaimana tata cara wudhu?")
    assert result.turn_index == 0
    assert result.resolution_kind == "first_turn"


def test_state_persisted_after_every_turn():
    retriever = _FakeRetriever({"Bagaimana tata cara wudhu?": [_hit("quran_id", "quran:5:6")]})
    store = _FakeStore()
    pipeline = _pipeline(retriever, store)
    pipeline.ask("conv-01", "Bagaimana tata cara wudhu?")
    pipeline.ask("conv-01", "Kalau lupa urutan?")
    assert len(store.load("conv-01").turns) == 2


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
