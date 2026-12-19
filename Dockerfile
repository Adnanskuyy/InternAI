# InternAI API image — v2 Week 8 @ §5.6.
# Python 3.13 slim + uv (the repo's lockfile toolchain).
FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Dependency layer FIRST: only pyproject.toml/uv.lock bust it, so editing app/
# or scripts/ never re-resolves or re-downloads the multi-GB torch stack.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Code after the dependency layer. source_truth/ is indexing input, not API
# runtime input, so it is intentionally absent (see .dockerignore).
COPY app/ ./app/
COPY scripts/ ./scripts/
COPY config/ ./config/
# scripts/evaluate_retrieval.py imports evaluation.metrics at module level and
# run_api.py imports build_retriever from it, so these two files are runtime
# dependencies of the API process (.dockerignore whitelists only them).
COPY evaluation/ ./evaluation/

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

# run_api.py reads QDRANT_URL / OPENAI_BASE_URL / RAG_MODEL / OPENAI_API_KEY
# from the environment; docker-compose.yml supplies them.
CMD ["uv", "run", "python", "scripts/run_api.py"]
