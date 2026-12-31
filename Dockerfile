FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY config ./config
COPY sql ./sql
COPY src ./src
COPY dbt ./dbt
COPY tests ./tests

CMD ["python", "-m", "src.cli", "ingest", "--source", "smartrecruiters"]
