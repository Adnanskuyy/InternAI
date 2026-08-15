from app.context.classifier import LexiconClassifier


def _classifier() -> LexiconClassifier:
    return LexiconClassifier()


def test_detect_language_arabic_script():
    assert _classifier().detect_language("ما هي صفة الوضوء الصحيح؟") == "ar"


def test_detect_language_id_vs_en():
    assert _classifier().detect_language("Bagaimana hukum air sedikit terkena najis?") == "id"
    assert _classifier().detect_language("What is the ruling on water impurity?") == "en"


def test_classify_topic_subtopic_issue():
    c = _classifier().classify("Bagaimana hukum air sedikit terkena najis?")
    assert c.topic == "thaharah"
    assert c.subtopic == "water_impurity"
    assert c.issue == "water_impurity"
    assert c.intent == "fiqh_question"


def test_classify_english_topic():
    c = _classifier().classify("What is the ruling on riba in Islam?", language="en")
    assert c.topic == "muamalah"


def test_classify_arabic_topic():
    c = _classifier().classify("ما هي صفة الوضوء الصحيح؟")
    assert c.topic == "thaharah"


def test_source_preference():
    cl = _classifier()
    assert cl.classify("Apa bunyi ayat tentang wudhu?").source_preference == "quran"
    assert cl.classify("Hadis tentang wudhu apa saja?").source_preference == "hadith"
    assert cl.classify("Bagaimana tata cara wudhu?").source_preference == "any"


def test_intent_context_switch():
    c = _classifier().classify("Bagaimana hukum riba dalam Islam?", previous_topic="zakat")
    assert c.intent == "context_switch"


def test_intent_same_topic_not_switch():
    c = _classifier().classify("Apa saja rukun-rukun haji?", previous_topic="haji")
    assert c.intent == "fiqh_question"


def test_intent_evidence_lookup():
    c = _classifier().classify("Hadis yang tadi maksudnya apa?")
    assert c.intent == "evidence_lookup"


def test_intent_general_question_fallback():
    c = _classifier().classify("Terima kasih atas bantuannya")
    assert c.intent == "general_question"
    assert c.topic is None


def test_word_boundary_no_partial_token_match():
    assert _classifier().classify("Kalau ribanya sudah berjalan lama?").topic is None


def test_first_match_determinism():
    cl = _classifier()
    q = "Bagaimana tata cara shalat?"
    assert [cl.classify(q).topic for _ in range(3)] == ["shalat"] * 3
