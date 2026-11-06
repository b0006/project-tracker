FROM python:3.12-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        sqlite3 \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps via pyproject
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e ".[dev]"

# App code
COPY alembic.ini .
COPY alembic ./alembic
COPY src ./src

# Data dir (sqlite + attachments). Docker volume will be mounted here.
RUN mkdir -p /data/attachments

EXPOSE 8100

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8100"]
