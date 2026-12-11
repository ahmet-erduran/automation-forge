FROM ghcr.io/astral-sh/uv:0.13.9 AS uv
FROM python:3.12.16-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-cache --python /usr/local/bin/python
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-tur \
    && rm -rf /var/lib/apt/lists/*
RUN groupadd --system forge && useradd --system --gid forge --create-home forge \
    && install -d -o forge -g forge -m 0755 /run/forge
COPY forge ./forge
COPY alembic.ini ./
COPY migrations ./migrations
USER forge
CMD ["uvicorn", "forge.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
