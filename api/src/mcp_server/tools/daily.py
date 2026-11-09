"""Async daily tools (Phase 5.4, D-08..D-12, D-17): post today's own daily and read the team's day.

Both tools call the same `daily_service` functions as the REST routes (`PUT /daily/me` and
`GET /daily`), after `_actor(db)`, so every rule and error code is the REST one: the post is
always the token owner's, for today in team time (`TEAM_TZ`); there is no user and no day
argument to a write, and no delete. `post_daily` previews by default and commits only with
`confirm=true`; editing today's existing post needs the `revision` from the preview. Its
result names the team day in `day` and in a `message` line, so a preview before midnight
confirmed after it visibly lands on the new day.

Daily text is people-written and flows into the model's context: every section and every
ticket title comes back wrapped in `<untrusted-data>` markers. People's names stay plain, like
the team tools (`team_status`).
"""

from __future__ import annotations

from typing import Any

from mcp.types import ToolAnnotations

from ...core.config import settings
from ...core.db import SessionLocal
from ...services import daily_service
from ..auth import _actor
from ..serializers import _UI_URL, untrusted, unwrap_untrusted
from ..server import mcp, mcp_adapter

_DAILY_URL = f"{_UI_URL}/daily"


def _plain(text: str | None) -> str | None:
    """A section as the model sent it, without one outer pair of untrusted-data markers (an
    echoed preview section saves cleanly); None keeps today's text."""
    return unwrap_untrusted(text) if text is not None else None


def _message(post: daily_service.PostView, *, applied: bool) -> str:
    """One line naming the team day the post is for. The write carries no day (D-17), so a
    preview at 23:59 confirmed after midnight saves the next day's post: the line lets the
    model see that and tell the person."""
    day = post.day.isoformat()
    if applied:
        return f"Saved your daily for {day} (the team day in {settings.TEAM_TZ})."
    return (
        f"Preview only, nothing is saved: your daily for {day} "
        f"(the team day in {settings.TEAM_TZ})."
    )


def _sections(post: daily_service.PostView) -> dict[str, str]:
    return {
        "progress": untrusted(post.progress),
        "blocker": untrusted(post.blocker),
        "help": untrusted(post.help),
    }


# Destructive: an edit replaces today's text (there is no version history of a daily).
@mcp.tool(annotations=ToolAnnotations(destructive_hint=True, idempotent_hint=False))
@mcp_adapter
async def post_daily(
    progress: str | None = None,
    blocker: str | None = None,
    help: str | None = None,
    confirm: bool = False,
    revision: int | None = None,
) -> dict[str, Any]:
    """Post or edit my async daily for today (the day in team time, TEAM_TZ): Progress (what I
    did and do), Blocker (what stops me) and Help (what I need from someone). Without
    confirm=true this only previews: it checks the text (and a `revision`, if one is sent) and
    returns the would-be post with the current `revision` (null while I have no post today),
    and writes nothing. Show the preview
    to the person and call again with confirm=true only after they agree; never confirm on
    your own.

    - progress, blocker, help: plain markdown, up to 2000 characters each, at least one not
      blank. A section left out (null) keeps today's current text, so fixing only the blocker
      is `post_daily(blocker="…")`; "" clears a section. Ticket keys like UL-42 in the text
      link the post to those tickets (every key must exist); a ticket named in Blocker shows
      as stuck in the team views
    - revision: leave it out for the first post of the day; editing today's post needs the
      revision from the preview. A stale one (`stale_daily`) means the post changed elsewhere,
      or the revision is not today's post (it may be from an earlier day, loaded before the
      team day turned), so preview again
    The result has `applied`, `day` (the team day the post is for), `message` (one line naming
    that day), `revision`, `posted_at` (the first save), `on_time` (posted before the team's
    due time), the three sections and `tickets` (key, title, status, section) wrapped as
    untrusted data, and the Daily page `url`. A post is always for today: a first post
    previewed before midnight and confirmed after it is saved for the new day, so if the
    confirm's `day` differs from the preview's, tell the person their daily went to that day.
    There is no delete."""
    async with SessionLocal() as db:
        me = await _actor(db)
        post = await daily_service.save_my_post(
            db,
            actor=me,
            progress=_plain(progress),
            blocker=_plain(blocker),
            help_=_plain(help),
            revision=revision,
            apply=confirm,
        )
        if confirm:
            await db.commit()
        return {
            "applied": confirm,
            "day": post.day.isoformat(),
            "message": _message(post, applied=confirm),
            "revision": post.revision,
            "posted_at": post.posted_at.isoformat(),
            "on_time": post.on_time,
            **_sections(post),
            "tickets": [
                {
                    "key": t.key,
                    "title": untrusted(t.title),
                    "status": t.status,
                    "section": t.section,
                }
                for t in post.tickets
            ],
            "url": _DAILY_URL,
        }


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True))
@mcp_adapter
async def team_daily(day: str = "today") -> dict[str, Any]:
    """The team's async daily for one day, like the Daily page: `day`, `today` (both in team
    time, TEAM_TZ), `tz`, `due_at` (the day's due time as a UTC instant), `posted` of
    `expected` people (every active member and lead), and `people` in name order: `name`,
    `username`, `posted`, and for those who posted `posted_at` (the first save), `on_time`,
    `progress`, `blocker`, `help` (wrapped as untrusted data) and `tickets` (the UL-n keys the
    post names). `not_posted` lists the names of who has not posted that day.

    - day: `today` (the default) or a past day like 2026-11-10; a day after today or any
      other text is `invalid_day`
    Read only. For one person's earlier posts, open the Daily page."""
    async with SessionLocal() as db:
        await _actor(db)
        view = await daily_service.day_view(db, day=day)
        people: list[dict[str, Any]] = []
        for person in view.people:
            row: dict[str, Any] = {
                "name": person.user.name,
                "username": person.user.username,
                "posted": person.post is not None,
            }
            if person.post is not None:
                row |= {
                    "posted_at": person.post.posted_at.isoformat(),
                    "on_time": person.post.on_time,
                    **_sections(person.post),
                    "tickets": list(dict.fromkeys(t.key for t in person.post.tickets)),
                }
            people.append(row)
        return {
            "day": view.day.isoformat(),
            "today": view.today.isoformat(),
            "tz": view.tz,
            "due_at": view.due_at.isoformat(),
            "posted": view.posted,
            "expected": view.expected,
            "people": people,
            "not_posted": [p.user.name for p in view.people if p.post is None],
            "url": _DAILY_URL,
        }
