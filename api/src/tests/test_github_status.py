"""The lead's view of the automation (GH-06, PLAT-06; D-07, D-09, D-23, D-24; T-04-34).

`GET /github/status`: the worker heartbeat age (the REST adapter reads the heartbeat file, the
service never touches the worker), the webhook / token / sweep configuration as booleans only,
the inbox counts, the newest delivery and the undismissed unmapped count. Lead only, `require_lead`
first in the service.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient

from src.core.config import settings
from src.core.db import SessionLocal
from src.core.errors import ForbiddenError
from src.models import GithubDelivery, GithubUnmappedAccount, User
from src.services import github_service
from src.worker import health

URL = "/api/v1/github/status"
# Throwaway values; the test asserts none of them leaves the server.
SECRET = "status-test-secret-not-real-0123456789abcdef"
TOKEN = "ghp_statusTestTokenNotReal0123456789"
HOOK_ID = "424242"

NOW = datetime(2026, 11, 13, 12, 0, tzinfo=UTC)


@pytest.fixture
def heartbeat_path(tmp_path, monkeypatch) -> str:
    path = str(tmp_path / "worker.heartbeat")
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", path)
    return path


@pytest.fixture
def unconfigured(monkeypatch):
    for key in ("GITHUB_WEBHOOK_SECRET", "GITHUB_TOKEN", "GITHUB_HOOK_ID", "GITHUB_HOOK_SCOPE"):
        monkeypatch.setattr(settings, key, "")


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "GITHUB_WEBHOOK_SECRET", SECRET)
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", HOOK_ID)
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "org")


_n = iter(range(1, 100_000))


async def _delivery(
    *, event="pull_request", action="opened", status="done", received_at=NOW, **extra
) -> int:
    async with SessionLocal() as db:
        row = GithubDelivery(
            delivery_id=f"5a000000-0000-4000-8000-{next(_n):012d}",
            event=event,
            action=action,
            repo_full_name="ulbi-project-group-12/project-tracker",
            payload_json=None if status == "ignored" else "{}",
            received_at=received_at,
            status=status,
            **extra,
        )
        db.add(row)
        await db.commit()
        return row.id


async def _unmapped(login: str, gh_id: int, *, dismissed: bool = False) -> int:
    async with SessionLocal() as db:
        row = GithubUnmappedAccount(
            github_user_id=gh_id,
            login=login,
            first_seen=NOW,
            last_seen=NOW,
            dismissed_at=NOW if dismissed else None,
        )
        db.add(row)
        await db.commit()
        return row.id


# ── Authorization ────────────────────────────────────────────────────────────────────────────


async def test_a_member_gets_403(client: AsyncClient, member_auth, heartbeat_path):
    r = await client.get(URL, headers=member_auth)
    assert r.status_code == 403, r.text
    assert r.json()["code"] == "forbidden"


async def test_the_service_refuses_a_member_first(member: User):
    async with SessionLocal() as db:
        with pytest.raises(ForbiddenError):
            await github_service.status(db, actor=member, heartbeat=None, now=NOW)


# ── Configuration flags ──────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("unconfigured")
async def test_nothing_configured_and_no_heartbeat(client: AsyncClient, lead_auth, heartbeat_path):
    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "org": settings.GITHUB_ORG,
        "webhook_configured": False,
        "token_configured": False,
        "sweep_configured": False,
        "worker": {"age_seconds": None, "last_tick_ok": None},
        "queue": {"pending": 0, "failed": 0},
        "unmapped_count": 0,
        "last_delivery": None,
    }


@pytest.mark.usefixtures("configured")
async def test_configured_flags_are_booleans_and_no_secret_leaves(
    client: AsyncClient, lead_auth, heartbeat_path
):
    r = await client.get(URL, headers=lead_auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["webhook_configured"], body["token_configured"], body["sweep_configured"]) == (
        True,
        True,
        True,
    )
    for value in (SECRET, TOKEN, HOOK_ID, heartbeat_path, "heartbeat"):
        assert value not in r.text


async def test_the_sweep_needs_the_token_and_both_hook_settings(
    client: AsyncClient, lead_auth, heartbeat_path, monkeypatch
):
    monkeypatch.setattr(settings, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "GITHUB_HOOK_ID", HOOK_ID)
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "")
    assert (await client.get(URL, headers=lead_auth)).json()["sweep_configured"] is False
    monkeypatch.setattr(settings, "GITHUB_HOOK_SCOPE", "org")
    monkeypatch.setattr(settings, "GITHUB_TOKEN", "")
    body = (await client.get(URL, headers=lead_auth)).json()
    assert (body["token_configured"], body["sweep_configured"]) == (False, False)


# ── Worker heartbeat ─────────────────────────────────────────────────────────────────────────


async def test_the_heartbeat_age_is_whole_seconds_from_the_file(lead: User, tmp_path):
    path = str(tmp_path / "hb")
    health.write_heartbeat(path, ok=False, now=NOW - timedelta(seconds=4, milliseconds=700))
    async with SessionLocal() as db:
        view = await github_service.status(
            db, actor=lead, heartbeat=health.read_heartbeat(path), now=NOW
        )
    assert (view.worker.age_seconds, view.worker.last_tick_ok) == (4, False)


async def test_a_heartbeat_from_the_future_is_age_zero(lead: User):
    beat = {"ts": (NOW + timedelta(seconds=3)).isoformat(), "last_tick_ok": True}
    async with SessionLocal() as db:
        view = await github_service.status(db, actor=lead, heartbeat=beat, now=NOW)
    assert (view.worker.age_seconds, view.worker.last_tick_ok) == (0, True)


async def test_an_unreadable_heartbeat_has_no_age(lead: User):
    async with SessionLocal() as db:
        view = await github_service.status(db, actor=lead, heartbeat={"ts": "garbage"}, now=NOW)
    assert view.worker.age_seconds is None


async def test_the_route_reads_the_heartbeat_file(client: AsyncClient, lead_auth, heartbeat_path):
    health.write_heartbeat(heartbeat_path, ok=True, now=datetime.now(UTC) - timedelta(seconds=4))
    worker = (await client.get(URL, headers=lead_auth)).json()["worker"]
    assert worker["last_tick_ok"] is True
    assert 4 <= worker["age_seconds"] <= 30  # whole seconds; slack for a loaded machine


async def test_a_heartbeat_file_without_valid_json_is_not_parsed(
    client: AsyncClient, lead_auth, heartbeat_path
):
    with open(heartbeat_path, "w", encoding="utf-8") as fh:
        json.dump(["not", "a", "dict"], fh)
    worker = (await client.get(URL, headers=lead_auth)).json()["worker"]
    assert worker == {"age_seconds": None, "last_tick_ok": None}


# ── Inbox and unmapped counts ────────────────────────────────────────────────────────────────


async def test_queue_counts_last_delivery_and_unmapped(
    client: AsyncClient, lead_auth, heartbeat_path
):
    await _delivery(status="pending", received_at=NOW - timedelta(minutes=5))
    await _delivery(status="pending", received_at=NOW - timedelta(minutes=4))
    await _delivery(status="failed", received_at=NOW - timedelta(minutes=3), error="boom")
    await _delivery(status="done", received_at=NOW - timedelta(minutes=2))
    await _delivery(event="ping", action=None, status="ignored", received_at=NOW)
    await _unmapped("stranger", 201)
    await _unmapped("other-stranger", 202)
    await _unmapped("gone", 203, dismissed=True)

    body = (await client.get(URL, headers=lead_auth)).json()
    assert body["queue"] == {"pending": 2, "failed": 1}
    assert body["unmapped_count"] == 2
    last = body["last_delivery"]
    assert (last["event"], last["action"]) == ("ping", None)  # a ping counts as a delivery
    assert datetime.fromisoformat(last["received_at"]) == NOW
