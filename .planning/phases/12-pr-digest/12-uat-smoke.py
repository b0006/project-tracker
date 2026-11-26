"""Phase 12 UAT smoke driver (plan 12-07, PRD-05, D-11, D-18). Run only by `12-uat-smoke.sh`, which
migrates a throwaway database, creates `uat-lead` and `uat-member` and sets the environment.

Fake mode (the default): every Telegram call goes to the in-process fake Bot API
(`src/tests/telegram_helpers.FakeBotApi`), and the GitHub side is stored `pull_request` deliveries
(`github_service.inbox_row` + `enqueue`, no HTTP, no HMAC) of an org repo naming no ticket, drained
by the real worker tick (`loop.tick`). The clock travels (`time_machine`, tick=False) to instants
one day or more ahead of the real time, so the send step's wall clock is the travelled one. Steps:
the baseline, PR 1, one digest to the lead only, nothing the next hour, PR 2, one more digest (PR 2
under New, PR 1 under Waiting for review).

Real mode (`--real` AND `PR_DIGEST_REAL_YES=yes`, the lead's yes; else exit 2 before any network
call): the client is built from the settings (the lead's DEV bot token from the local `api/.env`;
refused when empty, and refused when `getMe` names the production bot), the lead binds their own
private chat through the real link flow (the deep link is printed once, to the lead's terminal),
`pr_digest_service.run` is called directly (the hourly job is off: `PR_DIGEST_ENABLED=false`) and
the worker's real send step delivers the one digest.

Output: statuses and counts only. Never a token, a chat id, a Telegram id or a link token (the one
deep link of real mode excepted).
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import time_machine
from sqlalchemy import func, select

from src.core.config import settings
from src.core.db import SessionLocal, engine
from src.integrations.telegram_client import TelegramClient
from src.models import (
    GithubPullRequest,
    OutboundTelegram,
    TelegramDestination,
    TelegramSubscription,
    TicketGitLink,
    User,
)
from src.services import github_service, pr_digest_service, telegram_service
from src.tests.telegram_helpers import FAKE_TOKEN, FakeBotApi, tg_client
from src.worker import loop

LEAD = "uat-lead"
MEMBER = "uat-member"
REPO = f"{settings.GITHUB_ORG}/uat-digest-sandbox"
AUTHOR: dict[str, Any] = {"login": "uat-octo-dev", "id": 90_777, "type": "User"}
# The outbox suite's hostile title (test_telegram_outbox.HOSTILE), copied so the driver imports no
# test module that pulls in pytest fixtures.
HOSTILE = "Fix <script> & \"x\" 'y'"
PRODUCTION_BOT = "ulbi12_bot"
FIXTURE = Path(__file__).resolve().parents[3] / (
    "api/src/tests/fixtures/github/pull_request_opened_draft.json"
)


class SmokeError(Exception):
    """A mismatch; its text names the step."""


def say(line: str) -> None:
    print(line, flush=True)


def check(cond: bool, step: str) -> None:
    if not cond:
        raise SmokeError(step)


# ── GitHub side: a stored delivery, as the receiver would have stored it ────────────────────────


def _iso(at: datetime) -> str:
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def pr_payload(number: int, *, title: str, created_at: datetime) -> dict[str, Any]:
    """A ready (not draft) `opened` delivery of an org repo whose title, head ref and body name no
    ticket, so it reaches the PR store only."""
    payload = copy.deepcopy(json.loads(FIXTURE.read_text(encoding="utf-8"))["payload"])
    payload["action"] = "opened"
    payload["number"] = number
    repo = payload["repository"]
    repo["full_name"] = REPO
    repo["owner"]["login"] = settings.GITHUB_ORG
    pr = payload["pull_request"]
    pr.update(
        number=number,
        title=title,
        body="",
        draft=False,
        state="open",
        merged=False,
        merged_at=None,
        closed_at=None,
        created_at=_iso(created_at),
        updated_at=_iso(created_at),
        html_url=f"https://github.com/{REPO}/pull/{number}",
        user={**pr["user"], **AUTHOR},
        requested_reviewers=[],
    )
    pr["head"]["ref"] = f"feature/change-{number}"
    pr["head"]["sha"] = uuid.uuid4().hex + uuid.uuid4().hex[:8]
    for side in ("head", "base"):
        if pr[side].get("repo"):
            pr[side]["repo"]["full_name"] = REPO
    return payload


async def store_delivery(number: int, *, title: str, created_at: datetime) -> None:
    raw = json.dumps(pr_payload(number, title=title, created_at=created_at)).encode("utf-8")
    row = github_service.inbox_row(
        event="pull_request", delivery_id=str(uuid.uuid4()), raw=raw, org=settings.GITHUB_ORG
    )
    check(row["status"] == "pending", f"PR {number}: the delivery was not stored as pending")
    async with SessionLocal() as db:
        check(await github_service.enqueue(db, row), f"PR {number}: the delivery was a duplicate")
        await db.commit()


# ── reads ───────────────────────────────────────────────────────────────────────────────────


async def user_named(username: str) -> User:
    async with SessionLocal() as db:
        user = (await db.execute(select(User).where(User.username == username))).scalar_one()
        return user


async def count(model: Any) -> int:
    async with SessionLocal() as db:
        return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def digest_rows() -> list[OutboundTelegram]:
    async with SessionLocal() as db:
        stmt = (
            select(OutboundTelegram)
            .where(OutboundTelegram.topic == pr_digest_service.TOPIC)
            .order_by(OutboundTelegram.id)
        )
        return list((await db.execute(stmt)).scalars().all())


async def subscriptions_of(user_id: int) -> int:
    async with SessionLocal() as db:
        stmt = (
            select(func.count())
            .select_from(TelegramSubscription)
            .join(
                TelegramDestination, TelegramDestination.id == TelegramSubscription.destination_id
            )
            .where(TelegramDestination.user_id == user_id)
        )
        return (await db.execute(stmt)).scalar_one()


# ── fake mode ─────────────────────────────────────────────────────────────────────────────────


def base_instant() -> datetime:
    """The next whole hour after the real time plus one day, at second 30. Moved on to Monday
    when it would fall on a Friday or a weekend in `TEAM_TZ`, so the Friday report job (whose
    reminder is a DM reason) never runs inside the smoke and DMs the member."""
    now = datetime.now(UTC)
    base = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1, days=1)
    tz = ZoneInfo(settings.TEAM_TZ)
    while base.astimezone(tz).weekday() >= 4:
        base += timedelta(days=1)
    return base + timedelta(seconds=30)


async def fake_tick(api: FakeBotApi, at: datetime) -> None:
    client = tg_client(api)
    try:
        with time_machine.travel(at, tick=False):
            result = await loop.tick(
                now=at, session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
            )
    finally:
        await client.aclose()
    check(result.ok, f"the worker tick at +{at - BASE} was not ok")


BASE = base_instant()


async def run_fake() -> None:
    check(settings.TELEGRAM_BOT_TOKEN == FAKE_TOKEN, "the settings do not hold the fake token")
    check(settings.PR_DIGEST_ENABLED, "PR_DIGEST_ENABLED is off")
    lead = await user_named(LEAD)
    member = await user_named(MEMBER)
    check(lead.telegram_chat_id is not None and member.telegram_chat_id is not None, "link")
    lead_chat, member_chat = lead.telegram_chat_id, member.telegram_chat_id
    api = FakeBotApi()

    def to_lead() -> list[dict[str, Any]]:
        return api.sent_to(lead_chat)

    def link_of(number: int) -> str:
        return f'href="https://github.com/{REPO}/pull/{number}"'

    # 1. The baseline: the first run subscribes the lead at the empty store; nothing is queued.
    await fake_tick(api, BASE)
    check(await subscriptions_of(lead.id) == 1, "baseline: the lead has no subscription")
    check(await subscriptions_of(member.id) == 0, "baseline: the member has a subscription")
    check(await digest_rows() == [], "baseline: a digest was queued")
    say("== baseline: ok (the lead subscribed, nothing queued)")

    # 2. PR 1 arrives as a stored delivery; the tick drains it into the store only.
    pr1_at = BASE + timedelta(minutes=10)
    await store_delivery(101, title="Add login rate limit", created_at=pr1_at)
    await fake_tick(api, pr1_at)
    check(await count(GithubPullRequest) == 1, "PR 1: not in the store")
    check(await count(TicketGitLink) == 0, "PR 1: a ticket link was written")
    say("== PR 1 drained: ok (1 stored PR, 0 ticket links)")

    # 3. The next hour queues one digest; the tick after it sends it, to the lead only.
    await fake_tick(api, BASE + timedelta(hours=1))
    rows = await digest_rows()
    check(len(rows) == 1 and rows[0].user_id == lead.id, "digest 1: not queued for the lead")
    await fake_tick(api, BASE + timedelta(hours=1, seconds=10))
    check(len(to_lead()) == 1, f"digest 1: {len(to_lead())} messages to the lead, expected 1")
    first = to_lead()[0]
    check(first.get("parse_mode") == "HTML", "digest 1: not HTML")
    check(link_of(101) in first["text"], "digest 1: no link to PR 1")
    check(api.sent_to(member_chat) == [], "digest 1: the member got a message")
    check([r.status for r in await digest_rows()] == ["sent"], "digest 1: the row is not sent")
    say("== digest 1: ok (1 message to the lead, 0 to the member)")

    # 4. Nothing new the hour after.
    await fake_tick(api, BASE + timedelta(hours=2))
    await fake_tick(api, BASE + timedelta(hours=2, seconds=10))
    check(len(to_lead()) == 1, "quiet hour: a second message went to the lead")
    check(len(await digest_rows()) == 1, "quiet hour: a digest was queued")
    say("== the next hour: ok (nothing new, nothing sent)")

    # 5. PR 2 arrives; the next hour sends one more: PR 2 under New, PR 1 under Waiting.
    pr2_at = BASE + timedelta(hours=2, minutes=20)
    await store_delivery(102, title="Show the review queue", created_at=pr2_at)
    await fake_tick(api, pr2_at)
    check(await count(GithubPullRequest) == 2, "PR 2: not in the store")
    await fake_tick(api, BASE + timedelta(hours=3))
    await fake_tick(api, BASE + timedelta(hours=3, seconds=10))
    check(len(to_lead()) == 2, f"digest 2: {len(to_lead())} messages to the lead, expected 2")
    text = to_lead()[1]["text"]
    new_at = text.find("<b>New</b>")
    waiting_at = text.find("<b>Waiting for review</b>")
    pr2_link, pr1_link = text.find(link_of(102)), text.find(link_of(101))
    check(0 <= new_at < pr2_link < waiting_at < pr1_link, "digest 2: the sections are wrong")
    check(api.sent_to(member_chat) == [], "digest 2: the member got a message")
    check(len(api.bodies("sendMessage")) == 2, "digest 2: a message went to another chat")
    check([r.status for r in await digest_rows()] == ["sent", "sent"], "digest 2: rows not sent")
    say("== digest 2: ok (PR 2 under New, PR 1 under Waiting for review; 2 messages in all)")


# ── real mode (the lead's yes only) ───────────────────────────────────────────────────────────


async def real_tick(client: TelegramClient) -> None:
    await loop.tick(
        now=datetime.now(UTC), session_factory=SessionLocal, stop=asyncio.Event(), telegram=client
    )


async def wait_for(client: TelegramClient, what: str, seconds: int, probe) -> None:
    deadline = time.monotonic() + seconds
    while True:
        await real_tick(client)
        if await probe():
            return
        if time.monotonic() > deadline:
            raise SmokeError(f"real: {what} did not happen within {seconds} s")
        await asyncio.sleep(2)


async def run_real() -> None:
    check(settings.telegram_enabled, "real: no TELEGRAM_BOT_TOKEN in api/.env (the dev bot)")
    check(not settings.PR_DIGEST_ENABLED, "real: PR_DIGEST_ENABLED must be false for this run")
    async with TelegramClient.maybe(settings) as client:
        check(client is not None, "real: no Telegram client")
        assert client is not None
        # Before any poll: never the production bot (a second poller would steal its updates).
        me = await client.call("getMe", {})
        check(me.outcome == "ok" and isinstance(me.result, dict), "real: getMe failed")
        check(
            str(me.result.get("username", "")).casefold() != PRODUCTION_BOT,
            "real: that is the production bot; use the dev bot",
        )
        say("== real: the bot answered and is not the production bot")

        async def bot_cached() -> bool:
            async with SessionLocal() as db:
                return bool((await telegram_service.state(db)).bot_username)

        await wait_for(client, "the bot name cached", 30, bot_cached)
        lead = await user_named(LEAD)
        async with SessionLocal() as db:
            actor = await db.get(User, lead.id)
            url, _expires = await telegram_service.create_user_link(
                db, actor=actor, now=datetime.now(UTC)
            )
            await db.commit()
        say("== real: open this link on your phone and press Start (shown once):")
        say(f"   {url}")

        async def bound() -> bool:
            return (await user_named(LEAD)).telegram_chat_id is not None

        await wait_for(client, "the lead's chat bind", 180, bound)
        say("== real: the lead's private chat is linked")

        async with SessionLocal() as db:
            await pr_digest_service.run(db, now=datetime.now(UTC))
            await db.commit()
        say("== real: baseline run done")
        opened = datetime.now(UTC) + timedelta(seconds=1)
        await store_delivery(201, title=HOSTILE, created_at=opened)
        await store_delivery(202, title="Show the review queue", created_at=opened)
        await asyncio.sleep(2)
        await real_tick(client)  # drains both deliveries into the store
        check(await count(GithubPullRequest) == 2, "real: the two PRs are not in the store")
        async with SessionLocal() as db:
            await pr_digest_service.run(db, now=datetime.now(UTC))
            await db.commit()
        rows = await digest_rows()
        check(len(rows) == 1, f"real: {len(rows)} digests queued, expected 1")

        async def sent() -> bool:
            return [r.status for r in await digest_rows()] == ["sent"]

        try:
            await wait_for(client, "the send", 90, sent)
        finally:
            say(f"== real: digest row status: {(await digest_rows())[0].status}")


async def main(real: bool) -> int:
    loop.configure_logging()
    try:
        await (run_real() if real else run_fake())
    except SmokeError as exc:
        print(f"uat smoke: FAIL: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    real = "--real" in sys.argv[1:]
    if real and os.environ.get("PR_DIGEST_REAL_YES") != "yes":
        print(
            "uat smoke: refused: --real needs the lead's yes (PR_DIGEST_REAL_YES=yes)",
            file=sys.stderr,
        )
        sys.exit(2)
    sys.exit(asyncio.run(main(real)))
