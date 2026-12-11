# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY prompts ./prompts
RUN uv sync --frozen --no-dev --no-install-project
RUN uv sync --frozen --no-dev

FROM python:3.12-slim-bookworm
RUN useradd --create-home --uid 10001 reviewer
WORKDIR /app
COPY --from=builder --chown=reviewer:reviewer /app/.venv /app/.venv
COPY --from=builder --chown=reviewer:reviewer /app/src /app/src
COPY --from=builder --chown=reviewer:reviewer /app/prompts /app/prompts
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONPATH="/app/src"
USER reviewer
ENTRYPOINT ["reviewer"]
