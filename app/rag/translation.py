import asyncio

_SERVICE_URL = "translate.googleapis.com"


class TranslationError(Exception):
    pass


def _default_translator(service_url: str | None):
    from googletrans import Translator

    return Translator(service_urls=[service_url]) if service_url else Translator()


async def _translate_all(texts: list[str], dest: str, translator) -> dict[str, str]:
    async with translator as t:
        results = await t.translate(texts, src="ar", dest=dest)
    return {r.origin: r.text for r in results}


def translate_batch(
    texts: list[str],
    dest: str,
    *,
    service_url: str | None = _SERVICE_URL,
    translator=None,
) -> dict[str, str]:
    if not texts:
        return {}
    tr = translator if translator is not None else _default_translator(service_url)
    try:
        return asyncio.run(_translate_all(texts, dest, tr))
    except Exception as exc:
        raise TranslationError(f"googletrans translation failed: {exc}") from exc


class GoogleTranslateTransformer:
    """Sync query_transformer: ar queries are replaced by their pre-translated text."""

    def __init__(self, cache: dict[str, str], dest: str):
        self._cache = dict(cache)
        self._dest = dest

    def __call__(self, text: str, lang: str) -> tuple[str, str]:
        if lang != "ar":
            return text, lang
        if text not in self._cache:
            raise TranslationError(f"no cached translation for query: {text[:80]!r}")
        return self._cache[text], self._dest
