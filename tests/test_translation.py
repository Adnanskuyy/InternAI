import pytest

from app.rag.translation import GoogleTranslateTransformer, TranslationError, translate_batch


class FakeResult:
    def __init__(self, origin: str, text: str):
        self.origin = origin
        self.text = text


class FakeTranslator:
    """Async-context-manager double mirroring googletrans 4.x: __aenter__ lifecycle,
    await translate(texts, src=..., dest=...) -> list of results (or single result)."""

    def __init__(self, results: list[FakeResult], fail: bool = False):
        self._results = results
        self._fail = fail
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def translate(self, texts, src=None, dest=None):
        self.calls.append({"texts": list(texts), "src": src, "dest": dest})
        if self._fail:
            raise RuntimeError("HTTP 5xx: banned")
        if isinstance(texts, str):
            return next(r for r in self._results if r.origin == texts)
        return [r for r in self._results if r.origin in texts]


AR_QUERY = "ما هي فرائض الوضوء؟"


def test_translate_batch_bulk_and_src_explicit():
    fake = FakeTranslator([FakeResult(AR_QUERY, "What are the obligations of wudu?")])
    out = translate_batch([AR_QUERY], "en", service_url=None, translator=fake)
    assert out == {AR_QUERY: "What are the obligations of wudu?"}
    assert fake.calls[0]["src"] == "ar" and fake.calls[0]["dest"] == "en"


def test_translate_batch_empty_is_noop():
    assert translate_batch([], "en", service_url=None, translator=FakeTranslator([])) == {}


def test_translate_batch_wraps_failures():
    fake = FakeTranslator([], fail=True)
    with pytest.raises(TranslationError, match="banned"):
        translate_batch([AR_QUERY], "en", service_url=None, translator=fake)


def test_transformer_non_ar_passthrough():
    t = GoogleTranslateTransformer({}, "id")
    assert t("Bagaimana cara wudhu?", "id") == ("Bagaimana cara wudhu?", "id")


def test_transformer_ar_uses_cache_and_returns_dest():
    t = GoogleTranslateTransformer({AR_QUERY: "Apa saja kewajiban wudhu?"}, "id")
    assert t(AR_QUERY, "ar") == ("Apa saja kewajiban wudhu?", "id")


def test_transformer_ar_cache_miss_raises():
    t = GoogleTranslateTransformer({}, "id")
    with pytest.raises(TranslationError, match="no cached translation"):
        t(AR_QUERY, "ar")
