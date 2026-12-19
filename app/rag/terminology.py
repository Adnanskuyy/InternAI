import json
import re
from pathlib import Path


def load_synonyms(path: Path) -> dict[str, list[str]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"synonyms file must be a non-empty object: {path}")
    for canonical, variants in data.items():
        if not isinstance(canonical, str) or not canonical.strip():
            raise ValueError(f"synonym key must be a non-empty string, got {canonical!r}")
        if not isinstance(variants, list) or not all(
            isinstance(v, str) and v.strip() for v in variants
        ):
            raise ValueError(f"synonym {canonical!r}: variants must be a list of non-empty strings")
    return data


def expand_query(query: str, synonyms: dict[str, list[str]]) -> str:
    appended: list[str] = []
    lowered = query.lower()
    for canonical, variants in synonyms.items():
        if re.search(rf"\b{re.escape(canonical)}\b", query, re.I):
            for variant in variants:
                if variant.lower() in lowered or variant in appended:
                    continue
                appended.append(variant)
    return f"{query} {' '.join(appended)}" if appended else query
