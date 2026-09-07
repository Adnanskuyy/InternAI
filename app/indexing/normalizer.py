from typing import Iterable, Iterator, Literal, Optional

from pydantic import BaseModel

from app.adapters.registry import ResolvedSource
from app.indexing.arabic_normalizer import light
from app.models.document import NormalizedDocument


class IndexedDocument(BaseModel):
    source_id: str
    source_type: Literal["quran", "hadith", "kitab"]
    source_name: str
    reference: str
    arabic: str
    indonesian: Optional[str] = None
    english: Optional[str] = None
    search_text: str
    search_ar: str = ""
    search_id: str = ""
    search_en: str = ""
    sources: list[str]
    raw_locator: dict | list[dict]
    metadata: dict


def compose_search_text(doc: NormalizedDocument) -> str:
    if doc.source_type == "quran":
        head = f"{doc.source_name} {doc.reference}"
        surah = f"Surah: {doc.metadata['surah_name']}"
    else:
        primary = doc.metadata.get("primary_reference")
        head = f"{doc.source_name} {primary}" if primary else f"{doc.source_name} {doc.reference}"
        surah = None
    lines = [head]
    if surah:
        lines.append(surah)
    lines.append(f"Arabic: {doc.arabic}")
    lines.append(f"Indonesian: {doc.indonesian}")
    lines.append(f"English: {doc.english}")
    return "\n".join(lines)


def _indexed(doc: NormalizedDocument, source_key: str, normalize_ar: bool = False) -> IndexedDocument:
    return IndexedDocument(
        source_id=doc.source_id, source_type=doc.source_type, source_name=doc.source_name,
        reference=doc.reference, arabic=doc.arabic, indonesian=doc.indonesian, english=doc.english,
        search_text=compose_search_text(doc),
        search_ar=light(doc.arabic) if normalize_ar else doc.arabic,
        search_id=doc.indonesian or "", search_en=doc.english or "",
        sources=[source_key], raw_locator=doc.raw_locator, metadata=dict(doc.metadata),
    )


def _merge_quran(
    by_id: dict[str, list[tuple[str, NormalizedDocument]]], normalize_ar: bool = False
) -> Iterator[IndexedDocument]:
    for entries in by_id.values():
        base_key, base = entries[0]
        sources = {base_key}
        raw_locators = [base.raw_locator]
        for other_key, other in entries[1:]:
            sources.add(other_key)
            raw_locators.append(other.raw_locator)
            if base.indonesian is None:
                base = base.model_copy(update={"indonesian": other.indonesian})
            if base.english is None:
                base = base.model_copy(update={"english": other.english})
        languages = sorted({e[1].metadata.get("language", "") for e in entries} - {""})
        metadata = dict(base.metadata)
        metadata.pop("language", None)
        metadata["languages"] = languages
        yield IndexedDocument(
            source_id=base.source_id, source_type=base.source_type, source_name=base.source_name,
            reference=base.reference, arabic=base.arabic,
            indonesian=base.indonesian, english=base.english,
            search_text=compose_search_text(base),
            search_ar=light(base.arabic) if normalize_ar else base.arabic,
            search_id=base.indonesian or "", search_en=base.english or "",
            sources=sorted(sources), raw_locator=raw_locators, metadata=metadata,
        )


def normalize_sources(
    resolved: Iterable[ResolvedSource], normalize_ar: bool = False
) -> Iterator[IndexedDocument]:
    quran_by_id: dict[str, list[tuple[str, NormalizedDocument]]] = {}
    for source in resolved:
        for doc in source.adapter.iter_documents(source.path):
            if doc.source_type == "quran":
                quran_by_id.setdefault(doc.source_id, []).append((source.source_id, doc))
            else:
                yield _indexed(doc, source.source_id, normalize_ar)
    yield from _merge_quran(quran_by_id, normalize_ar)
