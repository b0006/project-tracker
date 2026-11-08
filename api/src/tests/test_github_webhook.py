"""POST /api/v1/github/webhook: verified over the raw bytes, stored once, 202 (GH-01, D-08, D-09).

Deliveries are real sandbox fixtures re-signed by `github_helpers.signed` exactly as GitHub signs
them. Every refused request must leave `github_deliveries` empty.
"""

from __future__ import annotations

import asyncio
import itertools

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal, get_db
from src.main import app
from src.models import GithubDelivery

from .github_helpers import URL, load_fixture, signed, webhook_secret  # noqa: F401

DRAFT_PR = "pull_request_opened_draft"


async def _rows(maker=SessionLocal) -> list[GithubDelivery]:
    async with maker() as db:
        return list(
            (await db.execute(select(GithubDelivery).order_by(GithubDelivery.id))).scalars()
        )


async def _count(maker=SessionLocal) -> int:
    async with maker() as db:
        return (await db.execute(select(func.count()).select_from(GithubDelivery))).scalar_one()


# ── Task 1: the tracer ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("webhook_secret")
async def test_signed_draft_pr_is_stored_pending_and_answered_202(client: AsyncClient):
    fixture = load_fixture(DRAFT_PR)
    raw, headers = signed(fixture)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text
    assert r.json() == {"status": "queued"}

    rows = await _rows()
    assert len(rows) == 1
    row = rows[0]
    assert row.delivery_id == fixture["guid"]
    assert row.status == "pending"
    assert row.event == "pull_request"
    assert row.action == "opened"
    assert row.repo_full_name == "ulbi-project-group-12/tracker-webhook-sandbox"
    assert row.payload_json == raw.decode()  # the exact signed text, not a re-serialization
    assert row.attempts == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_redelivery_is_a_duplicate_and_stores_nothing_new(client: AsyncClient):
    raw, headers = signed(load_fixture(DRAFT_PR))
    first = await client.post(URL, content=raw, headers=headers)
    again = await client.post(URL, content=raw, headers=headers)
    assert first.json() == {"status": "queued"}
    assert again.status_code == 202
    assert again.json() == {"status": "duplicate"}
    assert await _count() == 1


@pytest.mark.usefixtures("webhook_secret")
async def test_the_same_delivery_posted_twice_concurrently_stores_one_row(
    client: AsyncClient, file_db
):
    # Two engines on one file DB (the in-memory test engine has a single connection and cannot
    # interleave two transactions): each request gets its own, like two uvicorn requests racing.
    makers = itertools.cycle(file_db)

    async def _db():
        async with next(makers)() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    try:
        raw, headers = signed(load_fixture(DRAFT_PR))
        results = await asyncio.gather(
            client.post(URL, content=raw, headers=headers),
            client.post(URL, content=raw, headers=headers),
        )
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert [r.status_code for r in results] == [202, 202]
    assert sorted(r.json()["status"] for r in results) == ["duplicate", "queued"]
    assert await _count(file_db[0]) == 1


@pytest.mark.usefixtures("webhook_secret")
async def test_one_changed_byte_is_refused_and_nothing_is_stored(client: AsyncClient):
    raw, headers = signed(load_fixture(DRAFT_PR))
    tampered = raw.replace(b'"draft":true', b'"draft":fals', 1)
    assert len(tampered) == len(raw) and tampered != raw
    r = await client.post(URL, content=tampered, headers=headers)
    assert r.status_code == 401, r.text
    assert r.json()["code"] == "invalid_signature"
    assert await _count() == 0


async def test_without_a_secret_every_delivery_is_refused(client: AsyncClient):
    # The suite runs with GITHUB_WEBHOOK_SECRET unset: the receiver fails closed.
    raw, headers = signed(load_fixture(DRAFT_PR))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "webhook_disabled"
    assert await _count() == 0
