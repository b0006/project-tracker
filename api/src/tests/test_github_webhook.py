"""POST /api/v1/github/webhook: verified over the raw bytes, stored once, 202 (GH-01, D-08, D-09).

Deliveries are real sandbox fixtures re-signed by `github_helpers.signed` exactly as GitHub signs
them. Every refused request must leave `github_deliveries` empty.
"""

from __future__ import annotations

import asyncio
import hmac
import itertools
import json
import logging

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal, get_db
from src.main import app
from src.models import GithubDelivery

from .github_helpers import (  # noqa: F401  (webhook_secret is a fixture)
    TEST_SECRET,
    URL,
    load_fixture,
    sign,
    signed,
    webhook_secret,
    with_owner,
)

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


# ── Task 2: hardening (edge rows 2, 3, 5) and ignored events ───────────────────

MAX = 5 * 1024 * 1024
GUID = "11111111-2222-3333-4444-555555555555"


def _ping(size: int | None = None) -> tuple[bytes, dict[str, str]]:
    """A signed `ping` body, padded to exactly `size` bytes when given."""
    base = {"zen": "", "hook_id": 1}
    if size is not None:
        empty = len(json.dumps(base, separators=(",", ":")).encode())
        base["zen"] = "x" * (size - empty)
    fixture = {"event": "ping", "guid": GUID, "payload": base}
    raw, headers = signed(fixture)
    if size is not None:
        assert len(raw) == size
    return raw, headers


def _raw_signed(raw: bytes, event: str = "pull_request") -> dict[str, str]:
    return {
        "X-GitHub-Event": event,
        "X-GitHub-Delivery": GUID,
        "X-Hub-Signature-256": sign(raw),
        "Content-Type": "application/json",
    }


@pytest.mark.usefixtures("webhook_secret")
async def test_a_body_of_exactly_the_cap_is_accepted(client: AsyncClient):
    raw, headers = _ping(MAX)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202, r.text[:200]
    assert r.json() == {"status": "ignored"}


@pytest.mark.usefixtures("webhook_secret")
async def test_one_byte_over_the_cap_is_413(client: AsyncClient):
    raw, headers = _ping(MAX + 1)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 413, r.text[:200]
    assert r.json()["code"] == "payload_too_large"
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_streamed_body_over_the_cap_is_413_without_content_length(client: AsyncClient):
    raw, headers = _ping(MAX + 1)

    async def chunks():
        for i in range(0, len(raw), 64 * 1024):
            yield raw[i : i + 64 * 1024]

    r = await client.post(URL, content=chunks(), headers=headers)
    assert r.status_code == 413, r.text[:200]
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_declared_length_over_the_cap_is_413_before_the_body_is_read(
    client: AsyncClient,
):
    read = []

    async def chunks():
        read.append(True)
        yield b"{}"

    headers = {**_raw_signed(b"{}"), "Content-Length": str(MAX + 1)}
    r = await client.post(URL, content=chunks(), headers=headers)
    assert r.status_code == 413
    assert r.json()["code"] == "payload_too_large"
    assert read == []  # refused on the header alone
    assert await _count() == 0


async def test_no_secret_is_503_even_for_an_oversized_body(client: AsyncClient):
    raw, headers = _ping(MAX + 1)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 503
    assert r.json()["code"] == "webhook_disabled"


@pytest.mark.usefixtures("webhook_secret")
async def test_a_sha1_only_signature_is_refused(client: AsyncClient):
    raw, headers = signed(load_fixture(DRAFT_PR))
    del headers["X-Hub-Signature-256"]
    headers["X-Hub-Signature"] = "sha1=" + hmac.new(TEST_SECRET.encode(), raw, "sha1").hexdigest()
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_signature"
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_signature_over_a_reserialized_body_is_refused(client: AsyncClient):
    fixture = load_fixture(DRAFT_PR)
    raw, headers = signed(fixture)  # signs the compact bytes
    spaced = json.dumps(fixture["payload"], ensure_ascii=False).encode()  # ", " and ": "
    assert spaced != raw
    r = await client.post(URL, content=spaced, headers=headers)
    assert r.status_code == 401
    # ...and the other way round: a signature over the spaced form does not verify the compact one
    headers["X-Hub-Signature-256"] = sign(spaced)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 401
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_the_wrong_secret_is_refused(client: AsyncClient):
    raw, headers = signed(load_fixture(DRAFT_PR), secret="another-secret-" + "z" * 40)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 401
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_signed_form_encoded_delivery_is_415(client: AsyncClient):
    raw = b"payload=%7B%22zen%22%3A%22x%22%7D"
    headers = {**_raw_signed(raw, "ping"), "Content-Type": "application/x-www-form-urlencoded"}
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 415
    assert r.json()["code"] == "unsupported_media_type"
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_an_unsigned_form_encoded_request_only_sees_401(client: AsyncClient):
    # Content type is checked after the signature: an unauthenticated caller learns nothing.
    headers = {**_raw_signed(b"x"), "Content-Type": "application/x-www-form-urlencoded"}
    r = await client.post(URL, content=b"payload=1", headers=headers)
    assert r.status_code == 401


@pytest.mark.usefixtures("webhook_secret")
@pytest.mark.parametrize("raw", [b"{}", b"", b"[]", b"null", b'"x"', b"{not json", b"\xff\xfe"])
async def test_a_signed_body_that_is_not_a_json_object_is_invalid_delivery(
    client: AsyncClient, raw: bytes
):
    r = await client.post(URL, content=raw, headers=_raw_signed(raw))
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_delivery"
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
@pytest.mark.parametrize(
    ("header", "value"),
    [
        ("X-GitHub-Delivery", None),
        ("X-GitHub-Event", None),
        ("X-GitHub-Delivery", "not a guid\nforged log line"),
        ("X-GitHub-Event", "Pull-Request"),
        ("X-GitHub-Delivery", "1234567"),  # under 8 characters
        ("X-GitHub-Event", "e" * 65),
    ],
)
async def test_missing_or_malformed_delivery_headers_are_invalid_delivery(
    client: AsyncClient, header: str, value: str | None
):
    raw, headers = signed(load_fixture(DRAFT_PR))
    if value is None:
        del headers[header]
    else:
        headers[header] = value
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 400, r.text
    assert r.json()["code"] == "invalid_delivery"
    assert await _count() == 0


@pytest.mark.usefixtures("webhook_secret")
async def test_a_ping_is_stored_ignored_without_its_payload(client: AsyncClient):
    raw, headers = _ping()
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202
    assert r.json() == {"status": "ignored"}
    (row,) = await _rows()
    assert (row.event, row.status, row.payload_json) == ("ping", "ignored", None)


@pytest.mark.usefixtures("webhook_secret")
@pytest.mark.parametrize("event", ["label", "check_run", "workflow_run"])
async def test_an_unhandled_event_is_stored_ignored_without_its_payload(
    client: AsyncClient, event: str
):
    fixture = {**load_fixture(DRAFT_PR), "event": event}
    raw, headers = signed(fixture)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202
    assert r.json() == {"status": "ignored"}
    (row,) = await _rows()
    assert row.event == event
    assert row.status == "ignored"
    assert row.payload_json is None
    # A redelivery of an ignored delivery is still a duplicate.
    again = await client.post(URL, content=raw, headers=headers)
    assert again.json() == {"status": "duplicate"}
    assert await _count() == 1


@pytest.mark.usefixtures("webhook_secret")
async def test_a_repository_outside_the_org_is_stored_ignored_without_its_payload(
    client: AsyncClient,
):
    raw, headers = signed(with_owner(load_fixture(DRAFT_PR), "someone-else"))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202
    assert r.json() == {"status": "ignored"}
    (row,) = await _rows()
    assert row.status == "ignored"
    assert row.payload_json is None
    assert row.repo_full_name == "someone-else/tracker-webhook-sandbox"


@pytest.mark.usefixtures("webhook_secret")
async def test_the_org_is_compared_case_insensitively(client: AsyncClient):
    raw, headers = signed(with_owner(load_fixture(DRAFT_PR), "Ulbi-Project-Group-12"))
    r = await client.post(URL, content=raw, headers=headers)
    assert r.json() == {"status": "queued"}
    (row,) = await _rows()
    assert row.status == "pending"
    assert row.payload_json == raw.decode()


@pytest.mark.usefixtures("webhook_secret")
async def test_refusals_never_log_the_signature_or_the_payload(client: AsyncClient, caplog):
    raw, headers = signed(load_fixture(DRAFT_PR))
    bad = {**headers, "X-Hub-Signature-256": "sha256=" + "0" * 64}
    with caplog.at_level(logging.INFO, logger="tracker.github"):
        await client.post(URL, content=raw, headers=bad)
        await client.post(URL, content=raw, headers=headers)
    text = caplog.text
    assert "0" * 64 not in text
    assert headers["X-Hub-Signature-256"] not in text
    assert TEST_SECRET not in text
    assert "closes UL-6" not in text


def test_load_fixture_rewrites_ticket_keys_word_bounded():
    fixture = load_fixture(DRAFT_PR, keys={1: 41, 6: 46})
    pr = fixture["payload"]["pull_request"]
    assert pr["title"] == "UL-41 First change"
    assert pr["body"] == "closes UL-46, see UL-7"  # UL-7 is not mapped, so it stays
    assert pr["head"]["ref"] == "feat/UL-41-first-branch"
