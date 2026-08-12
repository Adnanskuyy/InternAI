import json
from collections.abc import Iterator
from pathlib import Path

from app.models.document import NormalizedDocument

SUPPORTED_LANGUAGES = ("id", "en")

_REQUIRED_SURAH_FIELDS = (
    "id",
    "name",
    "transliteration",
    "translation",
    "type",
    "total_verses",
    "verses",
)
_REQUIRED_VERSE_FIELDS = ("id", "text", "translation")
EXPECTED_SURAH_COUNT = 114
EXPECTED_VERSE_COUNT = 6_236


class QuranAdapter:
    source_name = "Al-Quran"

    def __init__(self, language: str = "id"):
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"unsupported language {language!r}, expected one of {SUPPORTED_LANGUAGES}")
        self.language = language

    def validate_raw(self, path: Path) -> list[str]:
        data = self._load(path)
        if not isinstance(data, list) or len(data) != EXPECTED_SURAH_COUNT:
            return [f"root must be a list of {EXPECTED_SURAH_COUNT} surahs, got {len(data) if isinstance(data, list) else type(data).__name__}"]

        errors: list[str] = []
        seen_pairs: set[tuple[int, int]] = set()
        total_verses = 0

        for surah in data:
            surah_id = surah.get("id")
            for field in _REQUIRED_SURAH_FIELDS:
                if field not in surah:
                    errors.append(f"surah {surah_id}: missing field {field!r}")

            verses = surah.get("verses")
            if not isinstance(verses, list):
                errors.append(f"surah {surah_id}: 'verses' must be a list")
                continue

            declared_total = surah.get("total_verses")
            if isinstance(declared_total, int) and len(verses) != declared_total:
                errors.append(
                    f"surah {surah_id}: verses count {len(verses)} != total_verses {declared_total}"
                )
            total_verses += len(verses)

            for verse in verses:
                for field in _REQUIRED_VERSE_FIELDS:
                    if field not in verse:
                        errors.append(f"surah {surah_id}: verse missing field {field!r}")
                key = (surah_id, verse.get("id"))
                if key in seen_pairs:
                    errors.append(f"duplicate surah_id/verse_id pair {key}")
                seen_pairs.add(key)

        if total_verses != EXPECTED_VERSE_COUNT:
            errors.append(f"total verses {total_verses} != expected {EXPECTED_VERSE_COUNT}")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        data = self._load(path)
        for surah in data:
            for verse in surah["verses"]:
                reference = f"QS. {surah['transliteration']} [{surah['id']}]:{verse['id']}"
                translation = verse["translation"]
                yield NormalizedDocument(
                    source_id=f"quran:{surah['id']}:{verse['id']}",
                    source_type="quran",
                    source_name=self.source_name,
                    reference=reference,
                    arabic=verse["text"],
                    indonesian=translation if self.language == "id" else None,
                    english=translation if self.language == "en" else None,
                    search_text=self._build_search_text(surah, verse, reference),
                    metadata={
                        "surah_id": surah["id"],
                        "surah_name_ar": surah["name"],
                        "surah_name": surah["transliteration"],
                        "surah_translation": surah["translation"],
                        "revelation_type": surah["type"],
                        "total_verses": surah["total_verses"],
                        "language": self.language,
                    },
                )

    def _build_search_text(self, surah: dict, verse: dict, reference: str) -> str:
        translation_label = "English" if self.language == "en" else "Indonesian"
        return "\n".join(
            [
                "Al-Quran",
                reference,
                f"Surah: {surah['transliteration']}",
                f"Arabic: {verse['text']}",
                f"{translation_label}: {verse['translation']}",
            ]
        )

    @staticmethod
    def _load(path: Path) -> list:
        try:
            with path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot load {path}: {exc}") from exc
