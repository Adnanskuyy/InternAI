from pathlib import Path
from typing import Iterator, Optional

from app.adapters.base import load_json
from app.models.document import NormalizedDocument

SURAH_FIELDS = ("id", "name", "transliteration", "translation", "type", "total_verses", "verses")
VERSE_FIELDS = ("id", "text", "translation")


class QuranAdapter:
    source_name = "Al-Quran"

    def __init__(self, language: str):
        if language not in ("id", "en"):
            raise ValueError(f"unknown language: {language!r}")
        self.language = language

    def validate_raw(
        self,
        path: Path,
        *,
        expected_surahs: Optional[int] = None,
        expected_ayat: Optional[int] = None,
    ) -> list[str]:
        errors: list[str] = []
        try:
            data = load_json(path)
        except Exception as exc:  # noqa: BLE001 - validator reports, never raises
            return [f"{path.name}: {exc}"]

        seen: set[tuple[int, int]] = set()
        total_ayat = 0
        for surah in data:
            sid = surah.get("id") if isinstance(surah, dict) else None
            if not isinstance(surah, dict):
                errors.append(f"{path.name}: surah entry is not an object")
                continue
            for field in SURAH_FIELDS:
                if field not in surah:
                    errors.append(f"{path.name}: surah {sid} missing field '{field}'")
            verses = surah.get("verses")
            total = surah.get("total_verses")
            if isinstance(verses, list) and isinstance(total, int) and len(verses) != total:
                errors.append(
                    f"{path.name}: surah {sid} has {len(verses)} verses but total_verses={total}"
                )
            if not isinstance(verses, list):
                continue
            for verse in verses:
                if not isinstance(verse, dict):
                    errors.append(f"{path.name}: surah {sid} verse entry is not an object")
                    continue
                vid = verse.get("id")
                for field in VERSE_FIELDS:
                    if field not in verse:
                        errors.append(f"{path.name}: surah {sid} verse {vid} missing field '{field}'")
                if isinstance(sid, int) and isinstance(vid, int):
                    if (sid, vid) in seen:
                        errors.append(f"{path.name}: duplicate surah_id+verse_id pair ({sid},{vid})")
                    seen.add((sid, vid))
                    total_ayat += 1
        if expected_surahs is not None and len(data) != expected_surahs:
            errors.append(f"{path.name}: expected {expected_surahs} surahs, found {len(data)}")
        if expected_ayat is not None and total_ayat != expected_ayat:
            errors.append(f"{path.name}: expected {expected_ayat} ayat, found {total_ayat}")
        return errors

    def iter_documents(self, path: Path) -> Iterator[NormalizedDocument]:
        data = load_json(path)
        file_name = path.name
        for surah in data:
            for verse in surah["verses"]:
                translation = verse["translation"]
                indonesian = translation if self.language == "id" else None
                english = translation if self.language == "en" else None
                yield NormalizedDocument(
                    source_id=f"quran:{surah['id']}:{verse['id']}",
                    source_type="quran",
                    source_name=self.source_name,
                    reference=f"QS. {surah['transliteration']}[{surah['id']}]:{verse['id']}",
                    arabic=verse["text"],
                    indonesian=indonesian,
                    english=english,
                    raw_locator={"file": file_name, "surah_id": surah["id"], "verse_id": verse["id"]},
                    metadata={
                        "language": self.language,
                        "surah_id": surah["id"],
                        "surah_name_ar": surah["name"],
                        "surah_name": surah["transliteration"],
                        "surah_translation": surah["translation"],
                        "revelation_type": surah["type"],
                        "total_verses": surah["total_verses"],
                    },
                )
