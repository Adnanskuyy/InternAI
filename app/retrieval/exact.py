import re
import logging
from dataclasses import dataclass

from app.adapters.registry import ResolvedSource

logger = logging.getLogger(__name__)

KIND_QURAN_NUMERIC = "quran_numeric"
KIND_QURAN_NAME = "quran_surah_name"
KIND_BUKHARI = "bukhari_primary"

# QS 2:183 / QS. 2:183 / QS 2.183 / Q.S 2:183
_NUMERIC_RE = re.compile(r"\bQ\.?\s*S\.?\s*(\d{1,3})\s*[:.]\s*(\d{1,3})\b", re.I)
# QS 2 ayat 183 / Surah 2 ayat 183
_NUMERIC_AYAT_RE = re.compile(
    r"\b(?:Q\.?\s*S\.?|Surah)\s+(\d{1,3})\s+ayat\s+(\d{1,3})\b", re.I
)
# HR Bukhari 5 / Hadis Bukhari 5 / Bukhari 690b  (matching is case-insensitive,
# so the suffix may arrive upper- or lowercase; the captured suffix is lowercased
# after matching and is used as a string key — never integer-parse it)
_BUKHARI_RE = re.compile(r"\b(?:HR\s+|Hadis\s+)?Bukhari\s+(\d{1,4}[a-z]?)\b", re.I)
# Al-Baqarah 183 / Surah Al-Baqarah ayat 183 — name must hit the alias map
_NAME_RE = re.compile(r"^(?:Surah\s+)?(.+?)\s+(?:ayat\s+)?(\d{1,3})\s*$", re.I)


def _normalize_name(name: str) -> str:
    # Canonical separator is "-" so the alias map keys are the familiar
    # "al-baqarah" form while "Al Baqarah"/"Al-Baqarah" queries both hit.
    return re.sub(r"[\s\-]+", "-", name.strip().lower())


def build_surah_aliases_from_pairs(pairs) -> dict[str, int]:
    aliases: dict[str, int | None] = {}
    for name, surah_id in pairs:
        key = _normalize_name(name)
        if key in aliases and aliases[key] != surah_id:
            # Real corpora share translation names across surahs (e.g. the
            # Indonesian "Bukit" covers both 15 Al-Hijr and 52 At-Tur). A name
            # mapping to several surahs is ambiguous and is excluded entirely:
            # exact resolution must never guess between conflicting ids.
            aliases[key] = None
            continue
        aliases.setdefault(key, surah_id)
    dropped = sorted(k for k, v in aliases.items() if v is None)
    if dropped:
        logger.warning("surah aliases dropped (ambiguous, never guessed): %s", dropped)
    return {k: v for k, v in aliases.items() if v is not None}


def build_surah_aliases(resolved: list[ResolvedSource]) -> dict[str, int]:
    pairs = []
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            if doc.source_type != "quran":
                continue
            meta = doc.metadata
            for field in ("surah_name", "surah_translation", "surah_name_ar"):
                value = meta.get(field)
                if isinstance(value, str) and value.strip():
                    pairs.append((value, meta["surah_id"]))
    return build_surah_aliases_from_pairs(pairs)


def build_bukhari_primary(resolved: list[ResolvedSource]) -> dict[str, list[str]]:
    by_ref: dict[str, list[str]] = {}
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            primary = doc.metadata.get("primary_reference")
            if isinstance(primary, str) and primary.strip():
                by_ref.setdefault(primary, []).append(doc.source_id)
    return {ref: sorted(ids) for ref, ids in by_ref.items()}


@dataclass
class ExactMatch:
    source_id: str
    matched_text: str
    kind: str


class ExactDetector:
    def __init__(
        self,
        surah_aliases: dict[str, int],
        bukhari_primary: dict[str, list[str]],
    ):
        self._aliases = {_normalize_name(k): v for k, v in surah_aliases.items()}
        self._bukhari = bukhari_primary

    def detect(self, query: str) -> list[ExactMatch]:
        matches: list[ExactMatch] = []
        numeric = [
            ExactMatch(f"quran:{int(s)}:{int(v)}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_RE.finditer(query)
            for s, v in [m.groups()]
        ]
        numeric += [
            ExactMatch(f"quran:{int(s)}:{int(v)}", m.group(0), KIND_QURAN_NUMERIC)
            for m in _NUMERIC_AYAT_RE.finditer(query)
            for s, v in [m.groups()]
        ]
        matches.extend(numeric)

        for m in _BUKHARI_RE.finditer(query):
            ref = m.group(1).lower()
            for sid in self._bukhari.get(ref, []):
                matches.append(ExactMatch(sid, m.group(0), KIND_BUKHARI))

        if not numeric:  # name matching only when no numeric reference present
            for m in _NAME_RE.finditer(query):
                surah = self._aliases.get(_normalize_name(m.group(1)))
                if surah is not None:
                    matches.append(
                        ExactMatch(f"quran:{surah}:{int(m.group(2))}", m.group(0), KIND_QURAN_NAME)
                    )
        return matches
