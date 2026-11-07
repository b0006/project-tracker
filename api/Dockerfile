FROM python:3.12-slim

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        sqlite3 \
        curl \
    && rm -rf /var/lib/apt/lists/*

# Python deps: exactly the set pinned in uv.lock, the same one CI tests (D-37). The export
# carries hashes, so pip refuses anything that differs from the lock. The project itself is not
# installed; the app runs from /app (src/ is importable from the working directory).
# uv 0.13.5 is older than the D-39 14-day minimum age.
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv export --locked --extra dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt && \
    pip install --no-cache-dir -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt

# App code
COPY alembic.ini .
COPY alembic ./alembic
COPY src ./src

# Data dir (sqlite + attachments). Docker volume will be mounted here.
RUN mkdir -p /data/attachments

EXPOSE 8100

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8100"]
