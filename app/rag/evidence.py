from dataclasses import dataclass, field

from app.retrieval.base import RetrievalHit


@dataclass
class Evidence:
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str
    score: float
    raw_locator: dict = field(default_factory=dict)

    def has_raw_file(self) -> bool:
        if "file" in self.raw_locator:
            return bool(self.raw_locator["file"])
        return any(
            isinstance(entry, dict) and entry.get("file")
            for entry in self.raw_locator.get("items", [])
        )


def _normalize_raw_locator(value) -> dict:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        return {"items": [entry for entry in value if isinstance(entry, dict)]}
    return {}


def build_evidences(hits: list[RetrievalHit], *, limit: int = 10) -> list[Evidence]:
    out: list[Evidence] = []
    for hit in hits[:limit]:
        payload = hit.payload or {}
        out.append(Evidence(
            evidence_id=f"EV-{len(out) + 1:03d}",
            source_id=payload.get("source_id", hit.source_id),
            source_type=payload.get("source_type", ""),
            source_name=payload.get("source_name", ""),
            reference=payload.get("reference", ""),
            arabic=payload.get("arabic", ""),
            indonesian=payload.get("indonesian") or payload.get("english") or "",
            score=hit.score,
            raw_locator=_normalize_raw_locator(payload.get("raw_locator")),
        ))
    return out
