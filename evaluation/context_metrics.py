from __future__ import annotations

from app.context.rewriter import normalize_standalone

RETRIEVAL_KINDS = {"first_turn", "anaphoric", "context_switch", "standalone"}

_REFERENCE_PREFIXES = {"hadis": "bukhari:", "ayat": "quran:", "generic": ""}


def expected_reference_ids(last_evidence_ids: list[str], reference_type: str) -> list[str]:
    prefix = _REFERENCE_PREFIXES[reference_type]
    return [source_id for source_id in last_evidence_ids if source_id.startswith(prefix)]


def evidence_reference_matches(
    resolved_ids: list[str], reference_type: str, previous_last_ids: list[str]
) -> bool:
    return set(resolved_ids) == set(expected_reference_ids(previous_last_ids, reference_type))


def standalone_matches(actual: str | None, expected: str | None) -> bool:
    if actual is None or expected is None:
        return False
    return normalize_standalone(actual) == normalize_standalone(expected)
