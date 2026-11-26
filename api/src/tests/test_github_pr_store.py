"""The PR store (Phase 12, PRD-01; D-02, D-04, D-08, D-17): one `github_pull_requests` row per
org PR, linked to a ticket or not, written only by `github_service`.

Reviews decide the stored `review_state` (`record_pr_review`: the newest review per reviewer, a
dismissal winning a tie). Every delivery is a signed fixture posted to the real receiver and
drained by a worker tick (`pr_digest_helpers`); Telegram stays off and no test reaches GitHub.
Time is passed explicitly.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from src.core.db import SessionLocal
from src.models import GithubPullRequest, TicketGitLink, User
from src.services import ticket_service

from .github_helpers import load_fixture
from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    REPO,
    _iso,
    deliver,
    msk,
    org_pr_fixture,
    pr_digest_worker,
    stored_prs,
)

pytestmark = pytest.mark.usefixtures("pr_digest_worker")

ALICE = {"login": "alice-gh", "id": 7001, "type": "User"}
BOB = {"login": "bob-gh", "id": 7002, "type": "User"}
CAROL = {"login": "carol-gh", "id": 7003, "type": "User"}

_review_ids = iter(range(9_100_000_001, 9_200_000_000))


def review_fixture(
    pr: dict,
    *,
    reviewer: dict[str, Any],
    state: str,
    submitted_at: datetime,
    action: str = "submitted",
) -> dict:
    """A `pull_request_review` delivery whose embedded PR and repository are those of the
    `pull_request` delivery `pr` (so the embedded snapshot equals the stored one)."""
    fixture = copy.deepcopy(load_fixture("pull_request_review_approved"))
    payload = fixture["payload"]
    fixture["action"] = action
    payload["action"] = action
    payload["pull_request"] = copy.deepcopy(pr["payload"]["pull_request"])
    payload["repository"] = copy.deepcopy(pr["payload"]["repository"])
    number = payload["pull_request"]["number"]
    review_id = next(_review_ids)
    payload["review"] = {
        "id": review_id,
        "state": state,
        "submitted_at": _iso(submitted_at),
        "commit_id": payload["pull_request"]["head"]["sha"],
        "html_url": f"https://github.com/{REPO}/pull/{number}#pullrequestreview-{review_id}",
        "user": dict(reviewer),
    }
    payload["sender"] = dict(reviewer)
    return fixture


async def _row(number: int) -> GithubPullRequest:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(GithubPullRequest).where(
                    GithubPullRequest.repo_full_name == REPO,
                    GithubPullRequest.pr_number == number,
                )
            )
        ).scalar_one()


async def _git_links() -> list[TicketGitLink]:
    async with SessionLocal() as db:
        return list((await db.execute(select(TicketGitLink).order_by(TicketGitLink.id))).scalars())


async def _ticket(reporter: User, title: str = "work") -> int:
    async with SessionLocal() as db:
        actor = await db.get(User, reporter.id)
        t = await ticket_service.create_ticket(
            db,
            actor=actor,
            title=title,
            body_md="",
            area="BACKEND",
            status="TODO",
            priority="MEDIUM",
            type="TASK",
            assignees=[],
            labels=[],
            due_date=None,
        )
        await db.commit()
        return t.id


def _fields(row: GithubPullRequest) -> dict[str, Any]:
    return {c.name: getattr(row, c.name) for c in GithubPullRequest.__table__.columns}


# ── Reviews (Task 1) ─────────────────────────────────────────────────────────────────────────


async def test_tracer_review_deliveries_decide_the_stored_review_state(client: AsyncClient):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(41, title="Tidy the cache layer", created_at=opened)
    await deliver(client, pr, None, at=opened)
    (row,) = await stored_prs()
    assert (row.pr_number, row.state, row.draft, row.review_state) == (
        41,
        "open",
        False,
        "review_required",
    )

    # Alice approves.
    t1 = msk(11, 12, 20)
    await deliver(
        client, review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=t1), None, at=t1
    )
    assert (await _row(41)).review_state == "approved"

    # Bob requests changes: any `changes_requested` wins over an approval.
    t2 = msk(11, 12, 30)
    await deliver(
        client,
        review_fixture(pr, reviewer=BOB, state="changes_requested", submitted_at=t2),
        None,
        at=t2,
    )
    assert (await _row(41)).review_state == "changes_requested"

    # Bob's review is dismissed (GitHub keeps its submitted_at): Alice's approval stands alone.
    t3 = msk(11, 12, 40)
    dismissed = review_fixture(
        pr, reviewer=BOB, state="dismissed", submitted_at=t2, action="dismissed"
    )
    await deliver(client, dismissed, None, at=t3)
    row = await _row(41)
    assert row.review_state == "approved"
    before = _fields(row)

    # Carol only comments: nothing changes, `updated_at` included.
    t4 = msk(11, 12, 50)
    await deliver(
        client, review_fixture(pr, reviewer=CAROL, state="commented", submitted_at=t4), None, at=t4
    )
    assert _fields(await _row(41)) == before

    # No ticket was named, so no link row exists.
    assert await _git_links() == []


async def test_reviews_json_keeps_the_newest_review_per_reviewer(client: AsyncClient):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(42, title="Speed up search", created_at=opened)
    await deliver(client, pr, None, at=opened)

    newer = msk(11, 12, 30)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="changes_requested", submitted_at=newer),
        None,
        at=newer,
    )
    row = await _row(42)
    assert row.reviews_json == {
        "7001": {
            "state": "changes_requested",
            "submitted_at": newer.isoformat(),
            "login": "alice-gh",
        }
    }
    assert row.review_state == "changes_requested"
    before = _fields(row)

    # An older approval by the same reviewer, delivered late, changes nothing.
    older = msk(11, 12, 20)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=older),
        None,
        at=msk(11, 12, 40),
    )
    assert _fields(await _row(42)) == before

    # A second reviewer gets an entry of their own.
    t = msk(11, 12, 50)
    await deliver(
        client, review_fixture(pr, reviewer=BOB, state="approved", submitted_at=t), None, at=t
    )
    row = await _row(42)
    assert set(row.reviews_json) == {"7001", "7002"}
    assert row.reviews_json["7002"] == {
        "state": "approved",
        "submitted_at": t.isoformat(),
        "login": "bob-gh",
    }
    assert row.review_state == "changes_requested"


@pytest.mark.parametrize("dismissal_first", [True, False])
async def test_a_dismissal_and_a_verdict_of_the_same_second_leave_the_dismissal(
    client: AsyncClient, dismissal_first: bool
):
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(43, title="Rework the sidebar", created_at=opened)
    await deliver(client, pr, None, at=opened)
    same = msk(11, 12, 20)
    verdict = review_fixture(pr, reviewer=ALICE, state="approved", submitted_at=same)
    dismissal = review_fixture(
        pr, reviewer=ALICE, state="dismissed", submitted_at=same, action="dismissed"
    )
    order = [dismissal, verdict] if dismissal_first else [verdict, dismissal]
    for i, fixture in enumerate(order):
        await deliver(client, fixture, None, at=msk(11, 12, 30 + i))

    row = await _row(43)
    assert row.reviews_json["7001"]["state"] == "dismissed"
    assert row.review_state == "review_required"


async def test_a_pr_naming_a_ticket_gets_its_link_and_its_store_row_with_one_review_state(
    client: AsyncClient, lead: User
):
    t = await _ticket(lead)
    opened = msk(11, 12, 10)
    pr = org_pr_fixture(44, title=f"UL-{t} work", created_at=opened)
    await deliver(client, pr, None, at=opened)
    at = msk(11, 12, 20)
    await deliver(
        client,
        review_fixture(pr, reviewer=ALICE, state="changes_requested", submitted_at=at),
        None,
        at=at,
    )

    (link,) = await _git_links()
    assert (link.ticket_id, link.kind, link.pr_number) == (t, "pr", 44)
    row = await _row(44)
    assert link.review_state == row.review_state == "changes_requested"
    assert link.reviews_json == row.reviews_json
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(GithubPullRequest))).scalar_one()
    assert count == 1
