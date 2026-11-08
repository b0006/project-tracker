"""The worker heartbeat (D-02): a small JSON file written after every tick, and the compose
healthcheck that reads it (`python -m src.worker.health`, exit 0 when younger than 60 s).

The file is replaced atomically (temp file in the same directory + `os.replace`), so a reader
never sees half a write. Its content is `{"ts": <ISO UTC>, "pid": …, "last_tick_ok": …}`; the age
comes from `ts` (the api and worker containers share the host clock), with the file mtime as a
fallback when the JSON cannot be read. No database and no network here: the healthcheck must stay
cheap and must not take the SQLite write lock.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HEARTBEAT_MAX_AGE_SECONDS = 60


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC)


def write_heartbeat(path: str, *, ok: bool, now: datetime | None = None) -> None:
    target = Path(path)
    data = {"ts": _now(now).isoformat(), "pid": os.getpid(), "last_tick_ok": ok}
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_heartbeat(path: str) -> dict[str, Any] | None:
    """The parsed heartbeat, or None when it is missing or unreadable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def heartbeat_age(path: str, now: datetime | None = None) -> float | None:
    """Seconds since the last heartbeat, or None when there is no heartbeat file."""
    now = _now(now)
    data = read_heartbeat(path)
    if data is not None:
        try:
            ts = datetime.fromisoformat(str(data["ts"]))
            if ts.tzinfo is not None:
                return (now - ts).total_seconds()
        except (KeyError, ValueError):
            pass
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    return now.timestamp() - mtime


def main(path: str | None = None, now: datetime | None = None) -> int:
    """0 when the heartbeat is younger than `HEARTBEAT_MAX_AGE_SECONDS`, else 1."""
    if path is None:
        from ..core.config import settings

        path = settings.WORKER_HEARTBEAT_PATH
    age = heartbeat_age(path, now)
    if age is None or age >= HEARTBEAT_MAX_AGE_SECONDS:
        print(f"worker unhealthy: heartbeat {'missing' if age is None else f'{age:.0f} s old'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
