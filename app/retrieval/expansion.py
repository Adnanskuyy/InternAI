import json
from pathlib import Path


class SynonymExpander:
    def __init__(self, path: Path):
        self._index: dict[str, tuple[str, list[str]]] = {}
        data = json.loads(path.read_text(encoding="utf-8"))
        for canonical, variants in data.items():
            for term in (canonical, *variants):
                self._index[term.lower()] = (canonical, variants)

    def expand(self, query: str) -> str:
        tokens = query.split()
        if not tokens:
            return query
        seen = {t.lower() for t in tokens}
        additions: list[str] = []
        for token in tokens:
            entry = self._entry_for(token)
            if entry is None:
                continue
            canonical, variants = entry
            for term in (canonical, *variants):
                if term.lower() not in seen:
                    seen.add(term.lower())
                    additions.append(term)
        return " ".join([*tokens, *additions])

    def _entry_for(self, token: str) -> tuple[str, list[str]] | None:
        key = token.lower()
        entry = self._index.get(key)
        if entry is not None:
            return entry
        if self._is_arabic(token) and key.startswith("ال"):
            return self._index.get(key[2:])
        return None

    @staticmethod
    def _is_arabic(token: str) -> bool:
        return any("\u0600" <= ch <= "\u06FF" for ch in token)
