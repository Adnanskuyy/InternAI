from app.models.document import NormalizedDocument

_PAYLOAD_FIELDS = (
    "source_key",
    "source_id",
    "source_type",
    "source_name",
    "reference",
    "arabic",
    "indonesian",
    "english",
    "search_text",
    "metadata",
    "raw_locator",
)


def build_payload(doc: NormalizedDocument, source_key: str, raw_locator: dict) -> dict:
    if not doc.search_text or not doc.search_text.strip():
        raise ValueError(f"empty search_text for {doc.source_id}")
    values = {
        "source_key": source_key,
        "source_id": doc.source_id,
        "source_type": doc.source_type,
        "source_name": doc.source_name,
        "reference": doc.reference,
        "arabic": doc.arabic,
        "indonesian": doc.indonesian,
        "english": doc.english,
        "search_text": doc.search_text,
        "metadata": dict(doc.metadata),
        "raw_locator": dict(raw_locator),
    }
    return {key: values[key] for key in _PAYLOAD_FIELDS}
