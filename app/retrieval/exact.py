import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

_QURAN_QS_RE = re.compile(r"\bq\.?\s*s\.?\s*(\d{1,3})\s*(?::|\.|ayat\s+)\s*(\d{1,3})\b", re.I)
_QURAN_SURAH_NUM_RE = re.compile(r"\bsura[th]?\s+(\d{1,3})\s+ayat\s+(\d{1,3})\b", re.I)
_BUKHARI_PREFIX_RE = re.compile(r"\b(?:hr\.?|hadis|hadits|hadith|shahih|sahih)\s+(?:al-?\s*)?bu[hk]hari\s+(\d{1,4})\b(?![a-z])", re.I)
_BUKHARI_BARE_RE = re.compile(r"\bbu[hk]hari\s+(\d{1,4})\b(?![a-z])", re.I)
_VERSE_AFTER_ALIAS_RE = re.compile(r"\s*(?:ayat\s+)?(\d{1,3})\b")


@dataclass(frozen=True)
class ExactMatch:
    kind: str
    source_id: str | None = None
    reference_number: str | None = None
    matched_text: str = ""


def normalize_alias(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = stripped.lower().replace("-", " ").replace("'", "")
    return " ".join(lowered.split())


def build_surah_alias_map(metadata_iter: Iterable[dict]) -> dict[str, tuple[int, bool]]:
    alias_map: dict[str, tuple[int, bool]] = {}
    for md in metadata_iter:
        surah_id = md.get("surah_id")
        if not isinstance(surah_id, int):
            continue
        for key, is_translation in (("surah_name", False), ("surah_name_ar", False), ("surah_translation", True)):
            name = md.get(key)
            if not name:
                continue
            alias = normalize_alias(str(name))
            if alias:
                alias_map.setdefault(alias, (surah_id, is_translation))
    return alias_map


class ExactDetector:
    def __init__(self, alias_map: dict[str, tuple[int, bool]] | None = None):
        self.alias_map = dict(alias_map or {})

    @classmethod
    def from_index(cls, client, collection: str) -> "ExactDetector":
        from qdrant_client import models

        metadata: list[dict] = []
        offset = None
        while True:
            page, offset = client.scroll(
                collection_name=collection,
                limit=1000,
                offset=offset,
                with_vectors=False,
                with_payload=["metadata"],
                scroll_filter=models.Filter(
                    must=[models.FieldCondition(key="source_type", match=models.MatchValue(value="quran"))]
                ),
            )
            metadata.extend(p.payload.get("metadata") or {} for p in page)
            if offset is None:
                break
        return cls(build_surah_alias_map(metadata))

    def detect(self, query: str) -> list[ExactMatch]:
        norm = normalize_alias(query)
        matches: list[ExactMatch] = []
        if not norm:
            return matches

        for m in _QURAN_QS_RE.finditer(norm):
            matches.append(ExactMatch(kind="quran", source_id=f"quran:{m.group(1)}:{m.group(2)}", matched_text=m.group(0)))
        for m in _QURAN_SURAH_NUM_RE.finditer(norm):
            matches.append(ExactMatch(kind="quran", source_id=f"quran:{m.group(1)}:{m.group(2)}", matched_text=m.group(0)))

        for alias, (surah_id, is_translation) in sorted(self.alias_map.items(), key=lambda kv: len(kv[0]), reverse=True):
            pos = norm.find(alias)
            while pos != -1:
                start_ok = pos == 0 or not norm[pos - 1].isalnum()
                end = pos + len(alias)
                end_ok = end == len(norm) or not norm[end].isalnum()
                if start_ok and end_ok:
                    m = _VERSE_AFTER_ALIAS_RE.match(norm[end:])
                    if m:
                        before = norm[max(0, pos - 7) : pos].rstrip()
                        has_ayat = "ayat" in norm[end : end + m.end()].lower()
                        if not is_translation or before.endswith(("surah", "surat")) or has_ayat:
                            matched = norm[pos : end + m.end()].strip()
                            matches.append(ExactMatch(kind="quran", source_id=f"quran:{surah_id}:{m.group(1)}", matched_text=matched))
                pos = norm.find(alias, pos + 1)

        for m in _BUKHARI_PREFIX_RE.finditer(norm):
            matches.append(ExactMatch(kind="bukhari", reference_number=m.group(1), matched_text=m.group(0)))
        for m in _BUKHARI_BARE_RE.finditer(norm):
            matches.append(ExactMatch(kind="bukhari", reference_number=m.group(1), matched_text=m.group(0)))

        seen: set[tuple] = set()
        unique: list[ExactMatch] = []
        for match in matches:
            key = (match.kind, match.source_id, match.reference_number)
            if key not in seen:
                seen.add(key)
                unique.append(match)
        return unique
