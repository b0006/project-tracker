"""Consistent SQLite snapshot: snapshot_db.py <source.db> <dest.sqlite>

Used by remote-install.sh right before `compose up`, which is when the api container runs
`alembic upgrade head` (review WR-12). It runs inside a throwaway container from the new api image,
so the host needs no sqlite3. The online-backup API copies a consistent state, including pages
still in the WAL, while the old api keeps serving. The script exits non-zero (and the deploy stops
before any migration) if the copy fails its integrity check.
Prints the alembic revision the snapshot is at, which is what a restore pairs it with.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


def main(src: Path, dst: Path) -> int:
    if not src.is_file():  # sqlite3.connect would silently create an empty database
        print(f"snapshot: {src} does not exist", file=sys.stderr)
        return 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".partial")
    tmp.unlink(missing_ok=True)
    s, d = sqlite3.connect(src), sqlite3.connect(tmp)
    try:
        s.backup(d)
    finally:
        s.close()
        d.close()
    con = sqlite3.connect(tmp)
    try:
        ok = con.execute("pragma integrity_check").fetchone()[0]
        try:
            rev = con.execute("select version_num from alembic_version").fetchone()
        except sqlite3.OperationalError:
            rev = None
    finally:
        con.close()
    if ok != "ok":
        tmp.unlink(missing_ok=True)
        print(f"snapshot: integrity check failed: {ok}", file=sys.stderr)
        return 1
    tmp.replace(dst)
    print(f"snapshot: {dst} {dst.stat().st_size} bytes, alembic {rev[0] if rev else 'none'}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__.splitlines()[0], file=sys.stderr)
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
