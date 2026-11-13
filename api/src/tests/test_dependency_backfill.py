"""The dependency backfill (Phase 9 D-11, D-13, D-14): the plan over many tickets and the
`backfill-dependencies` command. The JSON preview runs as a subprocess against a temp settings
file, the way the operator runs it; it must never open a database."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from src.core.dependency_backfill import BackfillRow, plan_backfill

API_ROOT = Path(__file__).resolve().parents[2]


def _env(tmp_path: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        "ENVIRONMENT": "development",
        "JWT_SECRET": "cli-test-secret-" + "x" * 40,
        "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path / 'cli.db'}",
        "ATTACHMENTS_DIR": str(tmp_path / "attachments"),
        "GITHUB_TOKEN": "",
        "TELEGRAM_BOT_TOKEN": "",
    }


def _cli(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "src.cli", *args],
        cwd=API_ROOT,
        env=_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )


_EXPORT = [
    {"id": 7, "key": "UL-7", "status": "DONE", "body_md": "**Зависимости.** Ничего не ждёт."},
    {"id": 8, "key": "UL-8", "status": "TODO", "body_md": "Без строки зависимостей."},
    {
        "id": 12,
        "key": "UL-12",
        "status": "TODO",
        "body_md": "Сделать.\n\n**Зависимости.** Нужны: UL-7, UL-8 (база). Разблокирует: UL-13.",
    },
]


def test_plan_over_three_tickets_adds_two_links_on_one():
    rows = [BackfillRow(id=t["id"], status=t["status"], body_md=t["body_md"]) for t in _EXPORT]
    plan = plan_backfill(rows, {})
    assert plan.links == {12: [7, 8]}
    assert plan.links_count == 2


def test_tracer_dry_run_over_a_json_export_writes_nothing(tmp_path: Path):
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_EXPORT, ensure_ascii=False), encoding="utf-8")

    r = _cli(tmp_path, "backfill-dependencies", "--from-json", str(export))

    assert r.returncode == 0, r.stdout + r.stderr
    assert "links: 2 to add on 1 ticket" in r.stdout, r.stdout
    assert "source export.json" in r.stdout
    assert str(tmp_path) not in r.stdout
    assert r.stdout.rstrip().endswith(
        "Preview only: nothing was written. Run again with --apply to write the links."
    )
    assert not (tmp_path / "cli.db").exists()
