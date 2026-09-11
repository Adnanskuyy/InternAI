import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

VALID_SOURCES = ("quran", "bukhari")


@dataclass(frozen=True)
class QueryAnalysis:
    intent: str
    topic: str | None
    subtopic: str | None = None
    issue: str | None = None
    source_preference: list[str] | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def load_topics(path: Path) -> dict[str, dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"topics file must be a non-empty object: {path}")
    for topic, entry in data.items():
        keywords = entry.get("keywords") if isinstance(entry, dict) else None
        sources = entry.get("sources") if isinstance(entry, dict) else None
        if not isinstance(keywords, list) or not keywords or not all(
            isinstance(k, str) and k.strip() for k in keywords
        ):
            raise ValueError(f"topic {topic!r}: keywords must be a non-empty list of strings")
        if not isinstance(sources, list) or not all(s in VALID_SOURCES for s in sources):
            raise ValueError(f"topic {topic!r}: sources must be a list drawn from {VALID_SOURCES}")
        subtopics = entry.get("subtopics") if isinstance(entry, dict) else None
        if subtopics is not None:
            if not isinstance(subtopics, dict) or not subtopics:
                raise ValueError(f"topic {topic!r}: subtopics must be a non-empty object")
            for key, keywords in subtopics.items():
                if not isinstance(keywords, list) or not keywords or not all(
                    isinstance(k, str) and k.strip() for k in keywords
                ):
                    raise ValueError(
                        f"topic {topic!r} subtopic {key!r}: keywords must be a non-empty list of strings"
                    )
    return data


def _keyword_hits(query: str, keyword: str) -> bool:
    if ARABIC_RE.search(keyword):
        return keyword in query
    return re.search(rf"\b{re.escape(keyword)}\b", query, re.I) is not None


def _match_subtopic(query: str, subtopics: dict) -> str | None:
    for key, keywords in subtopics.items():
        for keyword in keywords:
            if _keyword_hits(query, keyword):
                return key
    return None


def classify_query(query: str, topics: dict[str, dict]) -> QueryAnalysis:
    for topic, entry in topics.items():
        for keyword in entry["keywords"]:
            if _keyword_hits(query, keyword):
                issue = _match_subtopic(query, entry.get("subtopics") or {})
                return QueryAnalysis(
                    intent="fiqh_question",
                    topic=topic,
                    subtopic=issue,
                    issue=issue,
                    source_preference=list(entry["sources"]),
                )
    return QueryAnalysis(intent="other", topic=None)
