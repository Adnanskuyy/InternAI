import json
from pathlib import Path

import pytest

from app.rag.query_analyzer import QueryAnalysis, classify_query, load_topics

TOPICS = load_topics(Path("config/topics.json"))


def test_topics_shape():
    assert set(TOPICS) == {"thaharah", "salat", "zakat", "sawm", "hajj", "aqidah", "muamalah", "akhlak"}
    for entry in TOPICS.values():
        assert entry["keywords"] and set(entry["sources"]) <= {"quran", "bukhari"}


def test_analysis_matches_pedoman_161_shape():
    analysis = classify_query("Bagaimana cara wudhu yang benar?", TOPICS)
    d = analysis.as_dict()
    assert set(d) == {"intent", "topic", "subtopic", "issue", "source_preference"}


def test_indonesian_keyword_hits_topic():
    analysis = classify_query("Bagaimana hukum shalat ketika musafir?", TOPICS)
    assert analysis.intent == "fiqh_question"
    assert analysis.topic == "salat"
    assert analysis.source_preference == ["quran", "bukhari"]


def test_arabic_keyword_hits_topic():
    assert classify_query("ما هي فرائض الوضوء؟", TOPICS).topic == "thaharah"
    assert classify_query("ما حكم ترك الصلاة؟", TOPICS).topic == "salat"
    assert classify_query("ما هي أركان الإسلام؟", TOPICS).topic == "aqidah"
    assert classify_query("كيف يفرح الله بتوبة عبده؟", TOPICS).topic == "akhlak"


def test_english_keyword_hits_topic():
    analysis = classify_query("What are the five pillars of Islam?", TOPICS)
    assert analysis.topic == "aqidah"


def test_word_boundary_no_false_positive():
    assert classify_query(" embark on a journey", TOPICS).topic is None  # no 'riba' inside other words
    analysis = classify_query("The caravan did trade in goods", TOPICS)
    assert analysis.topic == "muamalah"  # 'trade' matches by word boundary


def test_no_hit_defaults_to_other():
    analysis = classify_query("hello world", TOPICS)
    assert analysis.intent == "other"
    assert analysis.topic is None
    assert analysis.subtopic is None and analysis.issue is None


def test_first_topic_in_file_order_wins():
    # 'wudhu' is listed under thaharah only; ordering matters when keywords overlap.
    assert classify_query("wudhu", TOPICS).topic == "thaharah"


def test_load_topics_rejects_bad_schema(tmp_path):
    bad = tmp_path / "topics.json"
    bad.write_text(json.dumps({"salat": {"keywords": [], "sources": ["quran"]}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_topics(bad)
    bad2 = tmp_path / "topics2.json"
    bad2.write_text(json.dumps({"salat": {"keywords": ["salat"], "sources": ["bible"]}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_topics(bad2)


def test_subtopic_hit_populates_subtopic_and_issue():
    analysis = classify_query("Bagaimana hukum air sedikit terkena najis?", TOPICS)
    assert analysis.topic == "thaharah"
    assert (analysis.subtopic, analysis.issue) == ("water_impurity", "water_impurity")
    assert classify_query("Bagaimana tata cara berwudhu yang benar?", TOPICS).subtopic == "wudhu"
    assert classify_query("Apa itu tauhid dan apa dalilnya?", TOPICS).subtopic == "tawhid"
    assert classify_query("كيف يفرح الله بتوبة عبده؟", TOPICS).subtopic == "repentance"
    assert classify_query("Bagaimana adab berbakti kepada kedua orang tua?", TOPICS).subtopic == "parents"


def test_subtopic_absent_returns_none():
    analysis = classify_query("Bagaimana hukum shalat ketika musafir?", TOPICS)
    assert analysis.topic == "salat"
    assert analysis.subtopic is None and analysis.issue is None


def test_subtopic_first_match_order():
    topics = {"t": {"keywords": ["k"], "sources": ["quran"], "subtopics": {"a": ["x"], "b": ["y"]}}}
    assert classify_query("k x y", topics).subtopic == "a"


def test_bertaubat_hits_akhlak():
    assert classify_query("Bagaimana cara bertaubat dari dosa?", TOPICS).topic == "akhlak"


def test_load_topics_rejects_bad_subtopics(tmp_path):
    bad = tmp_path / "t1.json"
    bad.write_text(
        json.dumps({"salat": {"keywords": ["salat"], "sources": ["quran"], "subtopics": {}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_topics(bad)
    bad2 = tmp_path / "t2.json"
    bad2.write_text(
        json.dumps({"salat": {"keywords": ["salat"], "sources": ["quran"], "subtopics": {"x": []}}}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_topics(bad2)
