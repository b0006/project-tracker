"""The worker loop (PLAT-06; D-02, D-03, D-09 prune): `tick` closes a due week with no request
arriving, survives a failing step, writes the heartbeat atomically; the healthcheck reads its
age; `python -m src.worker` stops cleanly on SIGTERM; the prune job keeps the inbox small.

Ticks are driven directly with a pinned clock (ADR 0013); one subprocess test runs the real
process against a migrated temp file DB.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal
from src.models import (
    ActivityEvent,
    AuthLink,
    Cycle,
    GithubDelivery,
    OutboundEmail,
    OutboundTelegram,
    ScheduledRun,
    TelegramLinkToken,
    TelegramState,
    Ticket,
    User,
)
from src.services import cycle_service, ticket_service
from src.services.authz import SYSTEM
from src.worker import health, loop, scheduler

from .test_reports import _travel

API_ROOT = Path(__file__).resolve().parents[2]

WEDNESDAY_W46 = datetime(2026, 11, 11, 9, tzinfo=UTC)
MONDAY_W47 = datetime(2026, 11, 16, 7, tzinfo=UTC)  # W46 ended at 2026-11-15 21:00 UTC


@pytest.fixture
def heartbeat(tmp_path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "worker.heartbeat"
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(path))
    return path


async def _ticket_in_week(factory, reporter: User, at: datetime, status: str = "TODO") -> int:
    with _travel(at):
        async with factory() as db:
            actor = await db.get(User, reporter.id)
            cycle = await cycle_service.ensure_current(db, at)
            t = await ticket_service.create_ticket(
                db,
                actor=actor,
                title="carry me",
                body_md="",
                area="BACKEND",
                status=status,
                priority="MEDIUM",
                type="TASK",
                assignees=[],
                labels=[],
                due_date=None,
            )
            await cycle_service.add_ticket(db, actor=SYSTEM, cycle=cycle, ticket=t, reason="plan")
            await db.commit()
            return t.id


async def _carries(factory, ticket_id: int) -> int:
    async with factory() as db:
        events = (
            (
                await db.execute(
                    select(ActivityEvent).where(
                        ActivityEvent.ticket_id == ticket_id,
                        ActivityEvent.kind == "CYCLE_CHANGE",
                    )
                )
            )
            .scalars()
            .all()
        )
        return len([e for e in events if e.payload_json.get("reason") == "carry_over"])


async def _weeks(factory) -> list[tuple[int, str]]:
    async with factory() as db:
        rows = await db.execute(select(Cycle.iso_week, Cycle.status).order_by(Cycle.iso_week))
        return [tuple(r) for r in rows.all()]


async def _tick(now: datetime) -> loop.TickResult:
    with _travel(now):
        return await loop.tick(
            now=now, session_factory=SessionLocal, client=None, stop=asyncio.Event()
        )


# ── tick ─────────────────────────────────────────────────────────────────────


async def test_tick_closes_a_due_week_once_with_no_request(alice, heartbeat):
    ticket_id = await _ticket_in_week(SessionLocal, alice, WEDNESDAY_W46)

    result = await _tick(MONDAY_W47)
    assert result.ok is True
    assert await _weeks(SessionLocal) == [(46, "closed"), (47, "active")]
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, ticket_id)
        w47 = (await db.execute(select(Cycle).where(Cycle.iso_week == 47))).scalar_one()
        assert ticket is not None and ticket.cycle_id == w47.id
    assert await _carries(SessionLocal, ticket_id) == 1

    again = await _tick(MONDAY_W47 + timedelta(seconds=5))
    assert again.ok is True
    assert await _weeks(SessionLocal) == [(46, "closed"), (47, "active")]
    assert await _carries(SessionLocal, ticket_id) == 1

    beat = json.loads(heartbeat.read_text(encoding="utf-8"))
    assert beat["last_tick_ok"] is True
    assert beat["pid"] == os.getpid()


async def test_a_failing_step_is_logged_and_never_stops_the_loop(
    alice, heartbeat, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    ticket_id = await _ticket_in_week(SessionLocal, alice, WEDNESDAY_W46)
    real = scheduler.run_due

    async def boom(*args, **kwargs):
        raise RuntimeError("scheduler exploded")

    monkeypatch.setattr(scheduler, "run_due", boom)
    with caplog.at_level("ERROR", logger="tracker.worker"):
        result = await _tick(MONDAY_W47)
    assert result.ok is False
    assert "scheduler exploded" in caplog.text
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is False
    # ensure_current ran in its own transaction before the failing step.
    assert await _weeks(SessionLocal) == [(46, "closed"), (47, "active")]
    assert await _carries(SessionLocal, ticket_id) == 1

    monkeypatch.setattr(scheduler, "run_due", real)
    assert (await _tick(MONDAY_W47 + timedelta(seconds=5))).ok is True
    assert json.loads(heartbeat.read_text(encoding="utf-8"))["last_tick_ok"] is True


async def test_a_set_stop_skips_the_remaining_steps(alice, heartbeat, monkeypatch):
    stop = asyncio.Event()

    async def stop_now(session_factory, now):
        stop.set()

    called = []

    async def run_due(*args, **kwargs):
        called.append(True)
        return []

    monkeypatch.setattr(loop, "_ensure_cycle", stop_now)
    monkeypatch.setattr(scheduler, "run_due", run_due)
    result = await loop.tick(now=MONDAY_W47, session_factory=SessionLocal, client=None, stop=stop)
    assert result.ok is True
    assert called == []
    assert heartbeat.exists()


async def test_api_and_worker_close_a_due_week_exactly_once(file_db):
    api_factory, worker_factory = file_db
    async with api_factory() as db:
        lead = User(username="lead", name="Lead", password_hash="!", role="lead", is_active=True)
        db.add(lead)
        await db.commit()
    ticket_id = await _ticket_in_week(api_factory, lead, WEDNESDAY_W46)

    async def ensure(factory):
        async with factory() as db:
            cycle = await cycle_service.ensure_current(db, MONDAY_W47)
            await db.commit()
            return cycle.key

    with _travel(MONDAY_W47):
        keys = await asyncio.gather(ensure(api_factory), ensure(worker_factory))
    assert keys == ["2026-W47", "2026-W47"]
    assert await _weeks(worker_factory) == [(46, "closed"), (47, "active")]
    assert await _carries(api_factory, ticket_id) == 1


# ── heartbeat and healthcheck ────────────────────────────────────────────────


def test_write_heartbeat_is_atomic_json(tmp_path):
    path = tmp_path / "hb"
    t = datetime(2026, 11, 13, 12, tzinfo=UTC)
    health.write_heartbeat(str(path), ok=True, now=t)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"ts": t.isoformat(), "pid": os.getpid(), "last_tick_ok": True}
    assert health.read_heartbeat(str(path)) == data
    # Only the heartbeat itself is left behind (the temp file was renamed over it).
    assert [p.name for p in tmp_path.iterdir()] == ["hb"]

    assert health.heartbeat_age(str(path), now=t + timedelta(seconds=59)) == 59
    health.write_heartbeat(str(path), ok=False, now=t + timedelta(seconds=10))
    assert health.read_heartbeat(str(path))["last_tick_ok"] is False
    assert health.heartbeat_age(str(path), now=t + timedelta(seconds=59)) == 49


def test_heartbeat_age_is_none_when_missing_and_mtime_when_unreadable(tmp_path):
    assert health.heartbeat_age(str(tmp_path / "missing")) is None
    assert health.read_heartbeat(str(tmp_path / "missing")) is None
    junk = tmp_path / "junk"
    junk.write_text("not json", encoding="utf-8")
    age = health.heartbeat_age(str(junk))
    assert age is not None and 0 <= age < 5


def test_healthcheck_exit_codes(tmp_path):
    path = tmp_path / "hb"
    t = datetime(2026, 11, 13, 12, tzinfo=UTC)
    health.write_heartbeat(str(path), ok=True, now=t)
    assert health.main(path=str(path), now=t + timedelta(seconds=59)) == 0
    assert health.main(path=str(path), now=t + timedelta(seconds=61)) == 1
    assert health.main(path=str(tmp_path / "missing"), now=t) == 1


def _env(**extra: str) -> dict[str, str]:
    env = {**os.environ, **extra}
    env.pop("ENVIRONMENT", None)
    return env


def test_healthcheck_module_reads_the_setting(tmp_path):
    missing = subprocess.run(
        [sys.executable, "-m", "src.worker.health"],
        cwd=API_ROOT,
        env=_env(WORKER_HEARTBEAT_PATH=str(tmp_path / "missing")),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert missing.returncode == 1, missing.stderr
    assert "Traceback" not in missing.stderr

    fresh = tmp_path / "fresh"
    health.write_heartbeat(str(fresh), ok=True)
    ok = subprocess.run(
        [sys.executable, "-m", "src.worker.health"],
        cwd=API_ROOT,
        env=_env(WORKER_HEARTBEAT_PATH=str(fresh)),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ok.returncode == 0, ok.stderr


def test_worker_process_writes_the_heartbeat_and_exits_0_on_sigterm(tmp_path):
    db = tmp_path / "worker.db"
    beat = tmp_path / "worker.heartbeat"
    env = _env(
        DATABASE_URL=f"sqlite+aiosqlite:///{db}",
        WORKER_TICK_SECONDS="0.5",
        WORKER_HEARTBEAT_PATH=str(beat),
    )
    migrated = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert migrated.returncode == 0, migrated.stderr

    proc = subprocess.Popen(
        [sys.executable, "-m", "src.worker"],
        cwd=API_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 30
        while not beat.exists() and time.monotonic() < deadline and proc.poll() is None:
            time.sleep(0.1)
        assert beat.exists(), proc.stderr.read() if proc.poll() is not None else "no heartbeat"
        assert json.loads(beat.read_text(encoding="utf-8"))["last_tick_ok"] is True

        proc.send_signal(signal.SIGTERM)
        code = proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    _out, err = proc.communicate()
    assert code == 0, err
    assert "Traceback" not in err


# ── prune ────────────────────────────────────────────────────────────────────


async def test_prune_keeps_the_inbox_small_once_a_day(alice):
    now = datetime(2026, 11, 13, 9, tzinfo=UTC)
    old = now - timedelta(days=31)
    recent = now - timedelta(days=29)
    async with SessionLocal() as db:
        for i, (status, received) in enumerate(
            [
                ("done", old),
                ("ignored", old),
                ("pending", old),
                ("failed", old),
                ("done", recent),
                ("ignored", recent),
            ]
        ):
            db.add(
                GithubDelivery(
                    delivery_id=f"d-{i}", event="ping", status=status, received_at=received
                )
            )
        db.add(
            ScheduledRun(
                job="friday_drafts",
                period_key="2026-W10",
                status="done",
                attempts=1,
                started_at=now - timedelta(days=181),
            )
        )
        db.add(
            ScheduledRun(
                job="friday_drafts",
                period_key="2026-W20",
                status="done",
                attempts=1,
                started_at=now - timedelta(days=179),
            )
        )
        await db.commit()

    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    assert ("prune", "2026-11-13", "done") in [(o.job, o.period_key, o.status) for o in outcomes]

    async with SessionLocal() as db:
        left = (
            await db.execute(
                select(GithubDelivery.delivery_id, GithubDelivery.status).order_by(
                    GithubDelivery.delivery_id
                )
            )
        ).all()
        assert [tuple(r) for r in left] == [
            ("d-2", "pending"),
            ("d-3", "failed"),
            ("d-4", "done"),
            ("d-5", "ignored"),
        ]
        periods = (await db.execute(select(ScheduledRun.job, ScheduledRun.period_key))).all()
        assert ("friday_drafts", "2026-W10") not in [tuple(p) for p in periods]
        assert ("friday_drafts", "2026-W20") in [tuple(p) for p in periods]

    # Once per TEAM_TZ day: later today nothing runs; 21:00 UTC is already tomorrow in Moscow.
    with _travel(now + timedelta(hours=2)):
        later = await scheduler.run_due(
            SessionLocal, now=now + timedelta(hours=2), stop=asyncio.Event()
        )
    assert [o for o in later if o.job == "prune"] == []
    tomorrow = datetime(2026, 11, 13, 21, tzinfo=UTC)
    with _travel(tomorrow):
        next_day = await scheduler.run_due(SessionLocal, now=tomorrow, stop=asyncio.Event())
    assert [(o.job, o.period_key) for o in next_day if o.job == "prune"] == [
        ("prune", "2026-11-14")
    ]
    async with SessionLocal() as db:
        n = (
            await db.execute(
                select(func.count()).select_from(ScheduledRun).where(ScheduledRun.job == "prune")
            )
        ).scalar_one()
        assert n == 2


async def test_prune_drops_week_old_links_and_finished_mail(alice):
    now = datetime(2026, 11, 13, 9, tzinfo=UTC)
    old = now - timedelta(days=8)
    young = now - timedelta(days=6)
    async with SessionLocal() as db:
        for i, created in enumerate([old, young]):
            db.add(
                AuthLink(
                    user_id=alice.id,
                    purpose="login",
                    token_hash=f"{i:064d}",
                    created_at=created,
                    expires_at=created + timedelta(minutes=15),
                )
            )
        for i, (status, created) in enumerate(
            [
                ("sent", old),
                ("failed", old),
                ("pending", old),
                ("sent", young),
                ("failed", young),
            ]
        ):
            db.add(
                OutboundEmail(
                    kind="login_link",
                    to_email="a@example.com",
                    subject=f"m-{i}",
                    status=status,
                    idempotency_key=f"outbound-prune-{i}",
                    created_at=created,
                    next_attempt_at=created,
                )
            )
        await db.commit()

    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    assert ("prune", "2026-11-13", "done") in [(o.job, o.period_key, o.status) for o in outcomes]

    async with SessionLocal() as db:
        links = (await db.execute(select(AuthLink.created_at))).scalars().all()
        assert links == [young]
        mail = (
            await db.execute(
                select(OutboundEmail.subject, OutboundEmail.status).order_by(OutboundEmail.id)
            )
        ).all()
        assert [tuple(m) for m in mail] == [
            ("m-2", "pending"),
            ("m-3", "sent"),
            ("m-4", "failed"),
        ]


async def test_prune_drops_week_old_telegram_tokens_and_finished_rows(alice):
    """Phase 6 (D-02, D-04, T-06-14): link tokens older than a week go, used or not; sent, failed
    and skipped outbound rows older than a week go; pending and sending rows stay whatever their
    age (they still have work to do), and the worker-state row is never touched."""
    now = datetime(2026, 11, 13, 9, tzinfo=UTC)
    old = now - timedelta(days=8)
    young = now - timedelta(days=6)
    async with SessionLocal() as db:
        for i, (created, used) in enumerate([(old, False), (old, True), (young, False)]):
            db.add(
                TelegramLinkToken(
                    user_id=alice.id,
                    purpose="user_link",
                    token_hash=f"{i:064d}",
                    created_at=created,
                    expires_at=created + timedelta(minutes=30),
                    used_at=created + timedelta(minutes=1) if used else None,
                )
            )
        for i, (status, created) in enumerate(
            [
                ("sent", old),
                ("failed", old),
                ("skipped", old),
                ("pending", old),
                ("sending", old),
                ("sent", young),
            ]
        ):
            db.add(
                OutboundTelegram(
                    kind="dm",
                    user_id=alice.id,
                    dedupe_key=f"tg-prune-{i}",
                    status=status,
                    created_at=created,
                    not_before=created,
                )
            )
        db.add(
            TelegramState(
                id=1, update_offset=42, last_update_at=old, notify_watermark=7, team_bound_at=old
            )
        )
        await db.commit()

    with _travel(now):
        outcomes = await scheduler.run_due(SessionLocal, now=now, stop=asyncio.Event())
    assert ("prune", "2026-11-13", "done") in [(o.job, o.period_key, o.status) for o in outcomes]

    async with SessionLocal() as db:
        tokens = (await db.execute(select(TelegramLinkToken.created_at))).scalars().all()
        assert tokens == [young]
        rows = (
            await db.execute(
                select(OutboundTelegram.dedupe_key, OutboundTelegram.status).order_by(
                    OutboundTelegram.id
                )
            )
        ).all()
        assert [tuple(r) for r in rows] == [
            ("tg-prune-3", "pending"),
            ("tg-prune-4", "sending"),
            ("tg-prune-5", "sent"),
        ]
        state = (await db.execute(select(TelegramState))).scalar_one()
        assert (state.update_offset, state.last_update_at, state.notify_watermark) == (42, old, 7)
        assert state.team_bound_at == old
