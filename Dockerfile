FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY app ./app
COPY config ./config
COPY scripts ./scripts

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "python", "scripts/run_api.py"]