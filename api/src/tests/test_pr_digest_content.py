"""What the PR digest says (Phase 12, PRD-02, PRD-03; D-02, D-03, D-14, D-15): end to end through
the worker's `pr_digest` job and one send on the fake Bot API. New lists the PRs first stored
since the lead's last digest and opened after the subscription began, Waiting for review the
whole review queue with ages; neither shows the lead's own PRs or a bot's.

PRs are seeded through the 12-02 helpers (`store_pr`, `set_review_state`); time is passed
explicitly.
"""

from __future__ import annotations

import pytest

from src.core.db import SessionLocal
from src.models import User

from .conftest import _mk_user
from .pr_digest_helpers import (  # noqa: F401  (pr_digest_worker is a fixture)
    LEAD_CHAT,
    REPO,
    enable_telegram,
    link,
    msk,
    outbound_rows,
    pr_digest_worker,
    seed_state,
    send_messages,
    set_review_state,
    store_pr,
    tick,
)
from .telegram_helpers import FakeBotApi

pytestmark = pytest.mark.usefixtures("pr_digest_worker")

NAME = REPO.split("/", 1)[1]
LEAD_GH_ID = 70_001
LEAD_GH_LOGIN = "Lead-GH"
SECOND_CHAT = 6161
ALICE = {"author_login": "alice", "author_github_id": 80_001}
BOB = {"author_login": "bob", "author_github_id": 80_002}
CAROL = {"author_login": "carol", "author_github_id": 80_003}
BOT = {"author_login": "renovate[bot]", "author_github_id": 80_009, "author_is_bot": True}


async def _bind_github(user: User, *, login: str | None, github_id: int | None) -> None:
    async with SessionLocal() as db:
        u = await db.get(User, user.id)
        u.github_login = login
        u.github_user_id = github_id
        await db.commit()


def _link(number: int) -> str:
    return f'<a href="https://github.com/{REPO}/pull/{number}">{NAME}#{number}</a>'


def _row(number: int, title: str, author: str, age: str, *tags: str) -> str:
    return f"{_link(number)} {title} \N{EM DASH} {author} ({age})" + "".join(
        f" \N{MIDDLE DOT} {t}" for t in tags
    )


async def test_tracer_the_digest_lists_new_and_waiting_under_the_leads_rules(
    lead, member, monkeypatch
):
    enable_telegram(monkeypatch)
    await seed_state()
    await _bind_github(lead, login=LEAD_GH_LOGIN, github_id=LEAD_GH_ID)
    await link(lead, LEAD_CHAT)
    api = FakeBotApi()

    # E: carol's PR, opened three days before the run and marked ready two days before it,
    # already waiting when the lead's subscription is baselined.
    await store_pr(
        105,
        title="Old waiting change",
        **CAROL,
        created_at=msk(8, 13),
        ready_at=msk(9, 13),
    )
    assert (await tick(api, now=msk(11, 12, 0, 30))).ok is True

    # Then the store gets, in this order:
    await store_pr(101, title="Alpha change", **ALICE, created_at=msk(11, 12, 10))  # A
    await store_pr(  # B: the lead's own, matched by the bound id
        102,
        title="Lead change",
        author_login="lead-gh",
        author_github_id=LEAD_GH_ID,
        created_at=msk(11, 12, 11),
    )
    await store_pr(103, title="Bump deps", **BOT, created_at=msk(11, 12, 12))  # C: a bot
    await store_pr(104, title="Draft idea", **BOB, draft=True, created_at=msk(11, 12, 13))  # D
    # F and G: opened before the subscription began (first stored now), reviewed already.
    await store_pr(106, title="Approved change", **ALICE, created_at=msk(10, 10))
    await set_review_state(REPO, 106, "approved")
    await store_pr(107, title="Needs rework", **BOB, created_at=msk(10, 11))
    await set_review_state(REPO, 107, "changes_requested")
    await store_pr(  # H: opened and merged within the hour
        108,
        title="Quick fix",
        **ALICE,
        state="merged",
        created_at=msk(11, 12, 20),
        updated_at=msk(11, 12, 40),
    )

    assert (await tick(api, now=msk(11, 13, 0, 30))).ok is True
    assert len(await outbound_rows()) == 1
    assert (await tick(api, now=msk(11, 13, 0, 40))).ok is True
    (msg,) = send_messages(api, LEAD_CHAT)
    assert msg["parse_mode"] == "HTML"
    assert msg["text"].split("\n") == [
        "<b>PR digest \N{MIDDLE DOT} 3 new \N{MIDDLE DOT} 2 waiting for review</b>",
        "<b>New</b>",
        _row(101, "Alpha change", "alice", "&lt;1h", "waiting for review"),
        _row(104, "Draft idea", "bob", "&lt;1h", "draft"),
        _row(108, "Quick fix", "alice", "&lt;1h", "merged"),
        "<b>Waiting for review</b>",
        _row(105, "Old waiting change", "carol", "2d"),
    ]
    for gone in ("Lead change", "Bump deps", "Approved change", "Needs rework"):
        assert gone not in msg["text"]
    assert [r.status for r in await outbound_rows()] == ["sent"]


async def test_a_lead_bound_by_login_only_gets_their_own_digest_without_their_prs(
    lead, member, monkeypatch
):
    enable_telegram(monkeypatch)
    await seed_state()
    second = await _mk_user("second", "Second Lead", role="lead")
    await _bind_github(lead, login=LEAD_GH_LOGIN, github_id=LEAD_GH_ID)
    await _bind_github(second, login="Second-Lead", github_id=None)
    await link(lead, LEAD_CHAT)
    await link(second, SECOND_CHAT)
    api = FakeBotApi()
    assert (await tick(api, now=msk(11, 12, 0, 30))).ok is True

    await store_pr(  # B: the first lead's own (by id)
        102,
        title="Lead change",
        author_login="lead-gh",
        author_github_id=LEAD_GH_ID,
        created_at=msk(11, 12, 10),
    )
    await store_pr(  # J: the second lead's own, by the login ignoring case
        110,
        title="Second change",
        author_login="second-lead",
        author_github_id=80_050,
        created_at=msk(11, 12, 11),
    )
    await store_pr(  # K: the first lead's login but another account's id: not the lead's
        111,
        title="Namesake change",
        author_login="lead-gh",
        author_github_id=80_077,
        created_at=msk(11, 12, 12),
    )

    assert (await tick(api, now=msk(11, 13, 0, 30))).ok is True
    assert len(await outbound_rows()) == 2
    assert (await tick(api, now=msk(11, 13, 0, 40))).ok is True

    (first,) = send_messages(api, LEAD_CHAT)
    assert first["text"].split("\n")[0] == (
        "<b>PR digest \N{MIDDLE DOT} 2 new \N{MIDDLE DOT} 2 waiting for review</b>"
    )
    assert "Second change" in first["text"] and "Namesake change" in first["text"]
    assert "Lead change" not in first["text"]

    (other,) = send_messages(api, SECOND_CHAT)
    lines = other["text"].split("\n")
    assert lines[0] == "<b>PR digest \N{MIDDLE DOT} 2 new \N{MIDDLE DOT} 2 waiting for review</b>"
    assert lines[2] == _row(102, "Lead change", "lead-gh", "&lt;1h", "waiting for review")
    assert lines[3] == _row(111, "Namesake change", "lead-gh", "&lt;1h", "waiting for review")
    assert "Second change" not in other["text"]
