"""WR-12: the deploy takes a consistent DB snapshot before `compose up` runs the migration.

`deploy/scripts/snapshot_db.py` is run for real against a WAL database; `remote-install.sh` is
checked for syntax and for taking the snapshot before `compose up`, inside the box contract."""

from __future__ import annotations

import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "deploy" / "scripts"
SNAPSHOT = SCRIPTS / "snapshot_db.py"
REMOTE = SCRIPTS / "remote-install.sh"


def _snap(src: Path, dst: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(SNAPSHOT), str(src), str(dst)], capture_output=True, text=True
    )


def test_snapshot_copies_uncheckpointed_wal_pages(tmp_path: Path):
    db = tmp_path / "tracker.db"
    live = sqlite3.connect(db)
    live.execute("pragma journal_mode=wal")
    live.execute("pragma wal_autocheckpoint=0")
    live.execute("create table alembic_version (version_num text)")
    live.execute("insert into alembic_version values ('0006')")
    live.execute("create table tickets (id integer primary key, title text)")
    live.executemany("insert into tickets (title) values (?)", [(f"t{i}",) for i in range(50)])
    live.commit()
    assert (tmp_path / "tracker.db-wal").stat().st_size > 0  # the rows are still in the WAL

    out = tmp_path / "backups" / "pre-deploy-REL.sqlite"
    r = _snap(db, out)
    live.close()

    assert r.returncode == 0, r.stderr
    assert "alembic 0006" in r.stdout
    copy = sqlite3.connect(out)
    try:
        assert copy.execute("select count(*) from tickets").fetchone() == (50,)
    finally:
        copy.close()
    assert not list(out.parent.glob("*.partial"))


def test_snapshot_refuses_a_missing_source(tmp_path: Path):
    r = _snap(tmp_path / "nope.db", tmp_path / "out.sqlite")
    assert r.returncode != 0
    assert not (tmp_path / "nope.db").exists() and not (tmp_path / "out.sqlite").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_remote_install_is_valid_bash():
    subprocess.run(["bash", "-n", str(REMOTE)], check=True)


def test_snapshot_runs_before_compose_up_and_stays_in_the_box_contract():
    text = REMOTE.read_text(encoding="utf-8")
    snap = text.index("snapshot_db.py")
    up = text.index("$DC up -d")
    assert text.index("$DC build") < snap < up
    block = text[text.index("# --- pre-deploy DB snapshot") : up]
    # Only the tracker's own data dir and image; no network, nothing host-wide, no edge.
    assert '-v "$DATA:/data"' in block and "--network none" in block and "--rm" in block
    assert '"ulbi-tracker-api:$REL"' in block
    assert "edge" not in block and "systemctl" not in block and "prune" not in block
    assert re.search(r'die "pre-deploy snapshot failed', block)
