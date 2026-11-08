"""POST /api/v1/github/webhook: verified over the raw bytes, stored once, 202 (GH-01, D-08, D-09);
then the next worker tick drains it and moves the tickets it names (GH-03, GH-04, D-15..D-17).

Deliveries are real sandbox fixtures re-signed by `github_helpers.signed` exactly as GitHub signs
them. Every refused request must leave `github_deliveries` empty.
"""

from __future__ import annotations

import asyncio
import copy
import hmac
import itertools
import json
import logging
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal, get_db
from src.main import app
from src.models import ActivityEvent, GithubDelivery, Ticket, TicketGitLink, User
from src.services import github_service, ticket_service, user_service
from src.worker import loop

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


# ── 04-05: the next worker tick drains the delivery and moves the tickets ──────────────────


@pytest.fixture
def heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "WORKER_HEARTBEAT_PATH", str(tmp_path / "worker.heartbeat"))


async def _ticket(reporter: User, status: str = "TODO", title: str = "work") -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status=status,
            priority="MEDIUM",
            type="TASK",
            assignees=[],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


async def _status(ticket_id: int) -> str:
    async with SessionLocal() as db:
        return (await db.get(Ticket, ticket_id)).status


async def _status_events(ticket_id: int) -> list[ActivityEvent]:
    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent)
            .where(ActivityEvent.ticket_id == ticket_id, ActivityEvent.kind == "STATUS_CHANGE")
            .order_by(ActivityEvent.id)
        )
        return list(rows.scalars())


async def _links(ticket_id: int) -> list[TicketGitLink]:
    async with SessionLocal() as db:
        rows = await db.execute(select(TicketGitLink).where(TicketGitLink.ticket_id == ticket_id))
        return list(rows.scalars())


async def _system_user_id() -> int:
    async with SessionLocal() as db:
        user = await user_service.github_system_user(db)
        await db.commit()
        return user.id


async def _tick() -> loop.TickResult:
    return await loop.tick(
        now=datetime.now(UTC), session_factory=SessionLocal, client=None, stop=asyncio.Event()
    )


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_a_queued_draft_pr_moves_its_tickets_on_the_next_tick(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice, title="branch and title")
    b = await _ticket(alice, title="closes in the body")
    c = await _ticket(alice, title="see in the body")
    fixture = load_fixture(DRAFT_PR, keys={1: a, 6: b, 7: c})
    raw, headers = signed(fixture)

    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202 and r.json() == {"status": "queued"}
    assert [row.status for row in await _rows()] == ["pending"]
    assert await _status(a) == "TODO"  # nothing happens until the worker runs

    assert (await _tick()).ok is True

    [row] = await _rows()
    assert row.status == "done" and row.processed_at is not None and row.attempts == 0
    assert await _status(a) == "IN_PROGRESS"  # head ref + title drive
    assert await _status(b) == "IN_PROGRESS"  # "closes UL-b" drives
    assert await _status(c) == "TODO"  # "see UL-c" only links
    [link_c] = await _links(c)
    assert link_c.drives is False and link_c.kind == "pr" and link_c.pr_number == 1
    [link_a] = await _links(a)
    assert link_a.drives is True and link_a.state == "open" and link_a.draft is True
    assert link_a.ref == f"feat/UL-{a}-first-branch"

    system_id = await _system_user_id()
    [event] = await _status_events(a)
    assert event.actor_id == system_id
    assert event.payload_json == {
        "source": "github",
        "repo": "ulbi-project-group-12/tracker-webhook-sandbox",
        "pr": 1,
        "ref": f"feat/UL-{a}-first-branch",
        "delivery_id": fixture["guid"],
        "field": "status",
        "from": "TODO",
        "to": "IN_PROGRESS",
    }
    assert len(await _status_events(b)) == 1
    assert await _status_events(c) == []

    # A redelivery of the same guid is a duplicate: one row, no second move.
    again = await client.post(URL, content=raw, headers=headers)
    assert again.status_code == 202 and again.json() == {"status": "duplicate"}
    assert await _count() == 1
    await _tick()
    assert len(await _status_events(a)) == 1
    assert len(await _status_events(b)) == 1


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_a_crash_mid_unit_leaves_the_row_pending_and_the_next_tick_applies_it_once(
    client: AsyncClient, alice: User, monkeypatch
):
    a = await _ticket(alice)
    raw, headers = signed(load_fixture(DRAFT_PR, keys={1: a}))
    assert (await client.post(URL, content=raw, headers=headers)).json() == {"status": "queued"}

    real = github_service.apply_pr_snapshot
    calls = {"n": 0}

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            await real(*args, **kwargs)  # the writes happen, then the unit dies
            raise RuntimeError("worker died mid-unit")
        return await real(*args, **kwargs)

    monkeypatch.setattr(github_service, "apply_pr_snapshot", flaky)

    await _tick()
    [row] = await _rows()
    assert row.status == "pending" and row.attempts == 1
    assert row.error == "RuntimeError: worker died mid-unit"
    assert await _status(a) == "TODO"  # rolled back with the unit
    assert await _links(a) == []

    await _tick()
    [row] = await _rows()
    assert row.status == "done" and row.attempts == 1
    assert await _status(a) == "IN_PROGRESS"
    assert len(await _status_events(a)) == 1
    assert len(await _links(a)) == 1


# ── 04-05 Task 2: staleness, the one backward move end to end, poison deliveries ─────────


def _variant(fixture: dict, **pr_fields) -> dict:
    out = copy.deepcopy(fixture)
    pr = out["payload"]["pull_request"]
    for key, value in pr_fields.items():
        pr[key] = value
    return out


async def _deliver(client: AsyncClient, fixture: dict, guid: str) -> None:
    raw, headers = signed(fixture, guid=guid)
    r = await client.post(URL, content=raw, headers=headers)
    assert r.status_code == 202 and r.json() == {"status": "queued"}, r.text
    await _tick()


GUIDS = [f"00000000-0000-4000-8000-00000000000{i}" for i in range(10)]


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_an_older_snapshot_changes_no_field_and_an_equal_one_applies(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice)
    draft = load_fixture(DRAFT_PR, keys={1: a})  # updated_at 2026-11-08T00:19:22Z
    await _deliver(client, draft, GUIDS[0])
    [link] = await _links(a)
    assert link.draft is True and link.ready_at is None
    stored_at = link.gh_updated_at
    assert await _status(a) == "IN_PROGRESS"

    # One second older, now ready: ignored field-wise, the ticket stays put.
    await _deliver(
        client,
        _variant(draft, draft=False, title=f"UL-{a} renamed", updated_at="2026-11-08T00:19:21Z"),
        GUIDS[1],
    )
    [link] = await _links(a)
    assert link.draft is True and link.title == f"UL-{a} First change"
    assert link.gh_updated_at == stored_at
    assert await _status(a) == "IN_PROGRESS"
    assert [r.status for r in await _rows()] == ["done", "done"]

    # The same second: applied (GitHub timestamps have 1 s granularity).
    await _deliver(
        client, _variant(draft, draft=False, updated_at="2026-11-08T00:19:22Z"), GUIDS[2]
    )
    [link] = await _links(a)
    assert link.draft is False and link.ready_at is not None
    assert await _status(a) == "IN_REVIEW"


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_only_the_closing_delivery_moves_a_ticket_back_and_a_person_wins_after(
    client: AsyncClient, alice: User
):
    a = await _ticket(alice)
    ready = _variant(load_fixture(DRAFT_PR, keys={1: a}), draft=False)
    await _deliver(client, ready, GUIDS[0])
    assert await _status(a) == "IN_REVIEW"

    closed = _variant(ready, state="closed", updated_at="2026-11-08T00:30:00Z")
    await _deliver(client, closed, GUIDS[1])
    assert await _status(a) == "IN_PROGRESS"  # the one backward move, in the closing unit

    # A person puts it back to review; a later delivery of the same closed PR never fights them.
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, a)
        await ticket_service.update_ticket(
            db, actor=await db.get(User, alice.id), ticket=ticket, patch={"status": "IN_REVIEW"}
        )
        await db.commit()
    await _deliver(client, _variant(closed, updated_at="2026-11-08T00:31:00Z"), GUIDS[2])
    assert await _status(a) == "IN_REVIEW"

    # BLOCKED is never touched, even by a reopened ready PR.
    async with SessionLocal() as db:
        ticket = await db.get(Ticket, a)
        await ticket_service.update_ticket(
            db, actor=await db.get(User, alice.id), ticket=ticket, patch={"status": "BLOCKED"}
        )
        await db.commit()
    await _deliver(client, _variant(ready, updated_at="2026-11-08T00:40:00Z"), GUIDS[3])
    assert await _status(a) == "BLOCKED"


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_a_pr_naming_no_existing_ticket_changes_nothing(client: AsyncClient, alice: User):
    a = await _ticket(alice)
    fixture = load_fixture(DRAFT_PR, keys={1: a + 1000, 6: a + 1001, 7: a + 1002})
    await _deliver(client, fixture, GUIDS[0])
    nothing = _variant(
        load_fixture(DRAFT_PR),
        title="No key here",
        body="just words",
        head={**load_fixture(DRAFT_PR)["payload"]["pull_request"]["head"], "ref": "chore/no-key"},
    )
    await _deliver(client, nothing, GUIDS[1])
    assert [r.status for r in await _rows()] == ["done", "done"]
    async with SessionLocal() as db:
        assert (await db.execute(select(func.count()).select_from(TicketGitLink))).scalar_one() == 0
    assert await _status(a) == "TODO"


POISON_TEXT = "poison-secret-body-text"


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_a_poison_delivery_ends_failed_after_5_attempts_and_never_blocks_the_queue(
    client: AsyncClient, alice: User, caplog
):
    a = await _ticket(alice)
    poison = {
        "action": "opened",
        "pull_request": {"number": POISON_TEXT, "title": f"{POISON_TEXT}\nsecond line"},
        "repository": {"full_name": "ulbi-project-group-12/x", "owner": {"login": "o", "id": 1}},
    }
    async with SessionLocal() as db:
        await github_service.enqueue(
            db,
            {
                "delivery_id": GUIDS[9],
                "event": "pull_request",
                "action": "opened",
                "repo_full_name": "ulbi-project-group-12/x",
                "payload_json": json.dumps(poison),
                "status": "pending",
            },
        )
        await db.commit()
    raw, headers = signed(load_fixture(DRAFT_PR, keys={1: a}), guid=GUIDS[0])
    assert (await client.post(URL, content=raw, headers=headers)).json() == {"status": "queued"}

    with caplog.at_level(logging.INFO, logger="tracker.worker"):
        await _tick()
    bad, good = await _rows()
    assert (bad.status, bad.attempts) == ("pending", 1)
    assert good.status == "done"  # processed on the same tick, behind the poison row
    assert await _status(a) == "IN_PROGRESS"

    for _ in range(6):
        await _tick()
    bad, _good = await _rows()
    assert bad.status == "failed" and bad.attempts == 5
    assert bad.error and len(bad.error) <= 500
    assert "\n" not in bad.error and POISON_TEXT not in bad.error
    assert "ValidationError" in bad.error and "pull_request.number" in bad.error
    assert POISON_TEXT not in caplog.text
    assert len(await _status_events(a)) == 1


@pytest.mark.usefixtures("webhook_secret", "heartbeat")
async def test_the_auto_add_after_a_github_move_is_marked_as_github(
    client: AsyncClient, alice: User
):
    """A GitHub move into IN_PROGRESS adds the ticket to the week; that CYCLE_CHANGE carries the
    same `source: github` marker, so the history credits "GitHub" rather than the system user's
    raw id (found in the pre-deploy browser check)."""
    a = await _ticket(alice, title="branch and title")
    fixture = load_fixture(DRAFT_PR, keys={1: a})
    raw, headers = signed(fixture)
    assert (await client.post(URL, content=raw, headers=headers)).status_code == 202
    assert (await _tick()).ok is True

    async with SessionLocal() as db:
        rows = await db.execute(
            select(ActivityEvent).where(
                ActivityEvent.ticket_id == a, ActivityEvent.kind == "CYCLE_CHANGE"
            )
        )
        [event] = list(rows.scalars())
    assert event.payload_json["reason"] == "auto_add"
    assert event.payload_json["source"] == "github"
    assert event.actor_id == await _system_user_id()
