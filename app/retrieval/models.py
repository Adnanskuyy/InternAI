from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    dim: int
    query_prefix: str | None


MODEL_CATALOG = {
    "e5-small": ModelSpec("intfloat/multilingual-e5-small", 384, "query: "),
    "e5-base": ModelSpec("intfloat/multilingual-e5-base", 768, "query: "),
    "e5-large": ModelSpec("intfloat/multilingual-e5-large", 1024, "query: "),
    "labse": ModelSpec("sentence-transformers/LaBSE", 768, None),
}
