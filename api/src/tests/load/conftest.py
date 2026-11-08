"""Fixtures for the PLAT-05 load test (D-28): a real migrated file DB and the real worker process.

The root conftest points the app at a shared in-memory DB (StaticPool: a single connection, so it
cannot show a lock). Here every test gets its own copy of a file DB built once per module by
`alembic upgrade head` in a subprocess (the real schema, FTS and append-only triggers, the
`github` system user). Engines come from `make_engine(url)`, so they carry the production
PRAGMAs (WAL, busy_timeout 5000) and BEGIN IMMEDIATE.

`load_db` points the app's `get_db` (REST handlers and the webhook receiver) and the module-level
`SessionLocal` at that file for one test and restores both afterwards. MCP-equivalent writers do
what MCP tools do: they open their own sessions and call the services directly.

`worker_process` starts `python -m src.worker` as a separate OS process on the same file, with a
0.2 s tick and its output captured to a log file, and stops it with SIGTERM (it must exit 0).
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.core import db as core_db
from src.core.db import get_db, make_engine
from src.main import app

API_ROOT = Path(__file__).resolve().parents[3]


def _env(**extra: str) -> dict[str, str]:
    """The child's environment: the test process's (minus production mode and any real GitHub
    token, so the network jobs are never due) plus `extra`."""
    env = {**os.environ, **extra}
    for key in ("ENVIRONMENT", "GITHUB_TOKEN", "GITHUB_HOOK_ID", "GITHUB_HOOK_SCOPE"):
        env.pop(key, None)
    return env


def url_of(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path}"


@pytest.fixture(scope="module")
def migrated_template(tmp_path_factory) -> Path:
    """A file DB at alembic head, built once per module."""
    path = tmp_path_factory.mktemp("load-template") / "template.db"
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=_env(DATABASE_URL=url_of(path)),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr
    # alembic closed its connection, so the WAL is checkpointed; drop any leftover side files.
    for side in (path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        side.unlink(missing_ok=True)
    return path


@dataclass
class LoadDb:
    path: Path
    url: str
    engine: AsyncEngine
    factory: async_sessionmaker[AsyncSession]

    def new_factory(self) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
        """A separate engine (its own connection pool, like another client) on the same file."""
        eng = make_engine(self.url)
        return eng, async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)


@pytest.fixture
async def load_db(migrated_template: Path, tmp_path: Path, monkeypatch):
    path = tmp_path / "load.db"
    shutil.copyfile(migrated_template, path)
    url = url_of(path)
    eng = make_engine(url)
    factory = async_sessionmaker(eng, expire_on_commit=False, class_=AsyncSession)

    async def _get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    monkeypatch.setattr(core_db, "SessionLocal", factory)
    try:
        yield LoadDb(path=path, url=url, engine=eng, factory=factory)
    finally:
        app.dependency_overrides.pop(get_db, None)
        await eng.dispose()


@dataclass
class WorkerProcess:
    proc: subprocess.Popen
    log_path: Path
    heartbeat: Path

    def log(self) -> str:
        return self.log_path.read_text(encoding="utf-8", errors="replace")

    def stop(self) -> int:
        """SIGTERM, then the exit code (the worker finishes its unit and exits 0)."""
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                return self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
                raise
        return self.proc.returncode


@pytest.fixture
def worker_process(load_db: LoadDb, tmp_path: Path) -> Iterator[WorkerProcess]:
    log_path = tmp_path / "worker.log"
    beat = tmp_path / "worker.heartbeat"
    with log_path.open("w", encoding="utf-8") as log_file:
        proc = subprocess.Popen(
            [sys.executable, "-m", "src.worker"],
            cwd=API_ROOT,
            env=_env(
                DATABASE_URL=load_db.url,
                WORKER_TICK_SECONDS="0.2",
                WORKER_HEARTBEAT_PATH=str(beat),
            ),
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    worker = WorkerProcess(proc=proc, log_path=log_path, heartbeat=beat)
    try:
        deadline = time.monotonic() + 30
        while not beat.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
        assert beat.exists(), f"the worker never ticked:\n{worker.log()}"
        yield worker
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
