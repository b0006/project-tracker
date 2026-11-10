# Build context: the repo root (deploy/compose.yml `context: ..`, docker-compose.yml `context: .`,
# both with `dockerfile: api/Dockerfile`), filtered by the allow-list in the root .dockerignore,
# so the image can carry the repo docs bundle (05-02, D-02).
FROM python:3.12-slim

WORKDIR /app

# Zone rules come only from the pinned `tzdata` wheel (R1 IN-02): an empty PYTHONTZPATH makes
# `zoneinfo` skip the image's /usr/share/zoneinfo, so offsets and DST rules are the same set
# that `core/timezones.ACCEPTED` is built from and the tests run against.
ENV PYTHONTZPATH=""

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
COPY api/pyproject.toml api/uv.lock ./
RUN uv export --locked --extra dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt && \
    pip install --no-cache-dir -r /tmp/requirements.txt && \
    rm /tmp/requirements.txt

# App code
COPY api/alembic.ini .
COPY api/alembic ./alembic
COPY api/src ./src

# The repo docs bundle (05-02, D-02), with its repo-relative layout: the worker runs this same
# image and its `docs_sync` job syncs these files into the Docs section once per bundle hash.
COPY docs/ARCHITECTURE.md /app/repo-docs/docs/ARCHITECTURE.md
COPY docs/pattern-library /app/repo-docs/docs/pattern-library
COPY docs/adr /app/repo-docs/docs/adr
COPY _docs/MCP-SETUP.md /app/repo-docs/_docs/MCP-SETUP.md
ENV DOCS_SOURCE_DIR=/app/repo-docs

# Data dir (sqlite + attachments). Docker volume will be mounted here.
RUN mkdir -p /data/attachments

EXPOSE 8100

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8100"]
