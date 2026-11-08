"""Doc comments over REST (Phase 5, 05-11: D-06, D-07, D-19, DOCS-02).

Any active member or lead comments on any page they can see, repo or team; comments list oldest
first; doc comments write no notification and no activity event (D-06); the github system user
never comments (D-07); a lead-only page's comments are 404 for a member, like the page (D-19).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.core.errors import ForbiddenError
from src.models import ActivityEvent, Notification
from src.services import docs_service, user_service

REPO = Path(__file__).resolve().parents[3]
BASE = "/api/v1/docs"
MISSING_ID = 999_999


@pytest.fixture
async def synced(_truncate) -> None:
    async with SessionLocal() as db:
        await docs_service.sync_repo_docs(db, root=REPO, source_ref="test")
        await db.commit()


async def _page_id(client: AsyncClient, auth: dict, path: str) -> int:
    r = await client.get(f"{BASE}/pages/by-path/{path}", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def _team_page(client: AsyncClient, lead_auth: dict, **body) -> dict:
    payload = {"path": "product/login", "title": "Login", "body_md": "## Flow\n\nSteps.\n", **body}
    r = await client.post(f"{BASE}/pages", json=payload, headers=lead_auth)
    assert r.status_code == 201, r.text
    return r.json()


async def _add(client: AsyncClient, auth: dict, page_id: int, body_md: str):
    return await client.post(
        f"{BASE}/pages/{page_id}/comments", json={"body_md": body_md}, headers=auth
    )


async def _list(client: AsyncClient, auth: dict, page_id: int):
    return await client.get(f"{BASE}/pages/{page_id}/comments", headers=auth)


async def _count(model) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_a_member_comments_on_a_repo_page_and_another_member_sees_it(
    client: AsyncClient, synced, member, member_auth, mk_user, login
):
    await mk_user("ivan", "Ivan")
    ivan_auth = await login(client, "ivan")
    page_id = await _page_id(client, member_auth, "tracker/architecture")

    r = await _add(client, member_auth, page_id, "  Is the **data model** current?  ")
    assert r.status_code == 201, r.text
    added = r.json()
    assert added["page_id"] == page_id
    assert added["author"] == {"id": member.id, "username": "member", "name": "Member"}
    assert added["body_md"] == "Is the **data model** current?"
    assert added["edited"] is False

    r = await _list(client, ivan_auth, page_id)
    assert r.status_code == 200, r.text
    assert r.json()["items"] == [added]


async def test_comments_list_oldest_first(client: AsyncClient, lead_auth, member_auth):
    page = await _team_page(client, lead_auth)
    for body in ("first", "second", "third"):
        assert (await _add(client, member_auth, page["id"], body)).status_code == 201
    r = await _list(client, lead_auth, page["id"])
    assert [c["body_md"] for c in r.json()["items"]] == ["first", "second", "third"]


async def test_a_lead_comments_on_a_team_page(client: AsyncClient, lead, lead_auth):
    page = await _team_page(client, lead_auth)
    r = await _add(client, lead_auth, page["id"], "Updated the flow.")
    assert r.status_code == 201, r.text
    assert r.json()["author"]["id"] == lead.id


async def test_an_archived_page_keeps_comments_open(client: AsyncClient, lead_auth, member_auth):
    page = await _team_page(client, lead_auth)
    r = await client.post(f"{BASE}/pages/{page['id']}/archive", headers=lead_auth)
    assert r.status_code == 200, r.text
    assert (await _add(client, member_auth, page["id"], "Still useful.")).status_code == 201


@pytest.mark.parametrize("body", ["", "   ", "\n\t", "x" * 100_001])
async def test_a_blank_or_oversized_body_is_422(client: AsyncClient, lead_auth, member_auth, body):
    page = await _team_page(client, lead_auth)
    r = await _add(client, member_auth, page["id"], body)
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "invalid_comment"


async def test_the_longest_body_is_accepted(client: AsyncClient, lead_auth, member_auth):
    page = await _team_page(client, lead_auth)
    assert (await _add(client, member_auth, page["id"], "x" * 100_000)).status_code == 201


async def test_a_missing_page_is_404(client: AsyncClient, member_auth):
    for r in (
        await _add(client, member_auth, MISSING_ID, "hello"),
        await _list(client, member_auth, MISSING_ID),
    ):
        assert r.status_code == 404, r.text
        assert r.json()["code"] == "not_found"


async def test_adding_a_comment_writes_no_notification_and_no_event(
    client: AsyncClient, lead_auth, member_auth
):
    page = await _team_page(client, lead_auth, body_md="## Flow\n\nAsk @lead.\n")
    notifications, events = await _count(Notification), await _count(ActivityEvent)
    r = await _add(client, member_auth, page["id"], "@lead please check this.")
    assert r.status_code == 201, r.text
    assert await _count(Notification) == notifications
    assert await _count(ActivityEvent) == events


async def test_the_github_system_user_never_comments(_truncate, client: AsyncClient, lead_auth):
    page = await _team_page(client, lead_auth)
    async with SessionLocal() as db:
        github = await user_service.github_system_user(db)
        with pytest.raises(ForbiddenError):
            await docs_service.add_comment(db, actor=github, page_id=page["id"], body_md="bot")
