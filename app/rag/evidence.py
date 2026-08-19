from pydantic import BaseModel

from app.retrieval.retriever import RetrievalHit


class Evidence(BaseModel):
    evidence_id: str
    source_id: str
    source_type: str
    source_name: str
    reference: str
    arabic: str
    indonesian: str | None
    english: str | None
    score: float
    raw_locator: dict


class EvidenceBuilder:
    def build(self, hits: list[RetrievalHit], *, max_evidence: int = 8) -> list[Evidence]:
        seen: set[str] = set()
        out: list[Evidence] = []
        for hit in hits:
            if hit.source_id in seen:
                continue
            seen.add(hit.source_id)
            out.append(
                Evidence(
                    evidence_id=f"EV-{len(out) + 1:03d}",
                    source_id=hit.source_id,
                    source_type=hit.source_type,
                    source_name=hit.source_name,
                    reference=hit.reference,
                    arabic=hit.arabic,
                    indonesian=hit.indonesian,
                    english=hit.english,
                    score=hit.score,
                    raw_locator=hit.raw_locator,
                )
            )
            if len(out) >= max_evidence:
                break
        return out
