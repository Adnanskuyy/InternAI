from app.retrieval.models import MODEL_CATALOG, ModelSpec


def test_catalog_keys_and_specs():
    assert list(MODEL_CATALOG) == ["e5-small", "e5-base", "e5-large", "labse"]
    assert MODEL_CATALOG["e5-small"] == ModelSpec("intfloat/multilingual-e5-small", 384, "query: ")
    assert MODEL_CATALOG["e5-base"] == ModelSpec("intfloat/multilingual-e5-base", 768, "query: ")
    assert MODEL_CATALOG["e5-large"] == ModelSpec("intfloat/multilingual-e5-large", 1024, "query: ")
    assert MODEL_CATALOG["labse"] == ModelSpec("sentence-transformers/LaBSE", 768, None)


def test_spec_is_frozen():
    spec = MODEL_CATALOG["e5-base"]
    try:
        spec.dim = 999
    except Exception:
        pass
    assert spec.dim == 768
