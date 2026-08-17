# Python 3.12 image for the Clause API + ingestion.
# Dependencies only — application code is mounted at runtime (see docker-compose.yml) so code
# edits don't trigger a rebuild of the heavy torch/docling layers.
# NOTE: keep this dep list in sync with services/api/pyproject.toml.
FROM python:3.12-slim

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/models \
    PYTHONUNBUFFERED=1

# System libs Docling / OCR need (opencv, image handling).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch first — far smaller than the default CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install \
        fastapi "uvicorn[standard]" pydantic pydantic-settings \
        sqlalchemy "psycopg[binary]" pgvector alembic \
        docling pymupdf sentence-transformers \
        anthropic langfuse tiktoken python-dotenv

WORKDIR /repo/services/api
