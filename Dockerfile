# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable


FROM python:3.12-slim-bookworm AS runtime

WORKDIR /app

RUN groupadd --system paydash \
    && useradd --system --gid paydash --create-home paydash \
    && mkdir -p /data \
    && chown -R paydash:paydash /data /app

COPY --from=builder --chown=paydash:paydash /app/.venv /app/.venv

ENV PATH="/app/.venv/bin:$PATH" \
    DB_PATH="/data/tutor.db" \
    PYTHONUNBUFFERED=1

USER paydash

VOLUME ["/data"]
EXPOSE 8000

CMD ["uvicorn", "paydash.main:app", "--host", "0.0.0.0", "--port", "8000"]
