FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md SUBMISSION.md ./
RUN pip install --upgrade pip==24.3.1 && \
    pip install --no-build-isolation ".[dev]"

COPY src/ ./src/
COPY tests/ ./tests/
COPY data/ ./data/
COPY reports/ ./reports/

RUN mkdir -p /app/reports

CMD ["python", "-m", "src.main"]