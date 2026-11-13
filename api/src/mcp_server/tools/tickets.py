"""Ticket tools: read the board, file and change tickets, comment, search, history.

Every write goes through the same services as REST (`ticket_service`, `comment_service`,
`search_service`; `log_event` underneath), so it lands
in the ticket history under the token owner's name and fans out notifications.

Every ticket row carries the cycle badges (`cycle`, `added_mid_cycle`, `carry_count`, D-16) from
one `cycle_service.ticket_cycle_info` call per result; `list_tickets` and `board` rows also carry
the REST `pr` summary from one `github_service.pr_summaries` call per result (D-25), and
`list_tickets`, `board`, `get_ticket`, `create_ticket` and `update_ticket` rows carry `phase`, the
roadmap phase number or None, from one `roadmap_service.phase_index` call (Phase 5.2 D-05). The
`phase` argument of `create_ticket` / `update_ticket` goes through `phase_nums.normalise_num`, the
one parser, so a JSON number such as 5.2 is refused rather than read as another phase.
`get_ticket`, `create_ticket` and `update_ticket` results carry `tz_refs` and `tz_items` (Phase 5.3
D-10, every item text wrapped) from one `tz_service.items_for_tickets` call; list rows do not, so
the token cost of lists stays flat. The `tz_refs` argument reaches `ticket_service`, the one place
links change (one TZ_CHANGE per change). Those three results also carry the ticket's dependencies
(Phase 9 D-09, D-17): `depends_on`, `needs` and `blocks` (every title wrapped), `ready` and
`blocked_by`, from one `dependency_service.ticket_block` call; the `depends_on` argument reaches
`ticket_service` too, where the lead/sub-lead rule runs (one silent DEPENDENCY_CHANGE per change).
The read
tools run `ensure_current` first and commit, so the badges are never a week stale on Monday
morning (D-12, RESEARCH A2).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ...core import timezones
from ...core.config import settings
from ...core.db import SessionLocal
from ...core.enums import AREAS, PRIORITIES, STATUSES, TYPES, VIEWS
from ...core.errors import BadRequestError, NotFoundError, UnprocessableError
from ...core.phase_nums import normalise_num
from ...core.ticket_keys import format_ticket_key, parse_ticket_ref
from ...models import ActivityEvent, Comment, Ticket, TicketAssignee, User
from ...schemas.comment import COMMENT_MAX_CHARS
from ...schemas.phase import PhaseNumInput
from ...schemas.team import my_work_response
from ...schemas.ticket import TicketCreate, TicketPatch, TicketRefInput, TzCodeInput
from ...services import (
    comment_service,
    cycle_service,
    dependency_service,
    docs_service,
    github_service,
    roadmap_service,
    search_service,
    team_query_service,
    tz_service,
    wip_service,
)
from ...services.authz import can_assign_others
from ...services.ticket_service import create_ticket as svc_create_ticket
from ...services.ticket_service import ensure_dependency_patch_allowed
from ...services.ticket_service import update_ticket as svc_update_ticket
from ...services.user_service import get_user_by_username_ci
from ..auth import _actor
from ..serializers import (
    _UI_URL,
    _ticket_brief,
    _ticket_full,
    _url,
    _user,
    _validation_message,
    cycle_dict,
    doc_url,
    history_payload,
    snippet_text,
    untrusted,
    untrusted_pr_rows,
    wip_warning_dicts,
)
from ..server import ToolError, mcp, mcp_adapter

# Board columns, in display order.
BOARD_COLUMNS = ["TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED"]
_MAX_LIMIT = 200


def _phase_of(t: Ticket, phases: dict[int, roadmap_service.PhaseRefView]) -> str | None:
    """The ticket's roadmap phase number, or None (Phase 5.2 D-05)."""
    ref = phases.get(t.phase_id) if t.phase_id is not None else None
    return ref.num if ref is not None else None


async def _resolve_phase(db, phase: Any) -> int | None:
    """A `phase` argument → a phase id: the string "none" is no phase; anything else goes through
    `normalise_num` (422 `invalid_phase_num`, numbers included) and must name a phase (422
    `unknown_phases` with `nums`)."""
    if isinstance(phase, str) and phase.strip().lower() == "none":
        return None
    num = normalise_num(phase)
    found = await roadmap_service.find_by_num(db, num)
    if found is None:
        raise UnprocessableError(
            "unknown_phases", f"Phase {num} does not exist.", extra={"nums": [num]}
        )
    return found.id


# ── Helpers ──────────────────────────────────────────────────────────────────


async def _get_ticket(db, ticket: TicketRefInput) -> Ticket:
    """`UL-42`, `42`, `#42` or 42 → the ticket. A malformed ref is `invalid_ticket_key`, a missing
    ticket `not_found`; `mcp_adapter` reports either code to the model (D-02)."""
    ticket_id = parse_ticket_ref(ticket)
    t = (
        await db.execute(
            select(Ticket).options(selectinload(Ticket.assignees)).where(Ticket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if t is None:
        raise NotFoundError("not_found", f"Ticket {format_ticket_key(ticket_id)} not found.")
    return t


async def _valid_usernames(db) -> list[str]:
    """The active people's usernames, for an "Unknown user" message (never the GitHub account)."""
    return list(
        (
            await db.execute(
                select(User.username)
                .where(User.is_active.is_(True), User.is_system.is_(False))
                .order_by(User.username)
            )
        )
        .scalars()
        .all()
    )


def _unknown_user_detail(name: str, valid: list[str]) -> str:
    return f"Unknown user '{name}'. Valid usernames: {', '.join(valid)}"


async def _resolve_usernames(
    db,
    usernames: list[str],
    actor: User,
    keep_ids: frozenset[int] = frozenset(),
    unknown: dict[int, str] | None = None,
) -> list[int]:
    """Usernames → active user ids. 'me' means the caller. Unknown names are an error,
    listing the valid ones, so the model can correct itself.

    `keep_ids` are the ticket's current assignees (`update_ticket`): a deactivated person among
    them still resolves, so the full current list `get_ticket` returned can be sent back with
    only the caller's own change (WR-01). Adding a deactivated person is still "Unknown user".

    With `unknown` (the assignee writers, IN-01), an unknown or deactivated name is not an error
    here: it becomes a negative id no user has, recorded in `unknown`, so `ticket_service` runs
    the assignment rule first (a plain member naming anyone else is `forbidden`) and only then
    refuses the id as not assignable; `_unknown_assignee` turns that refusal back into
    "Unknown user"."""
    ids: list[int] = []
    wanted = [u.strip() for u in usernames if u and u.strip()]
    for name in wanted:
        if name.lower() == "me":
            ids.append(actor.id)
            continue
        u = await get_user_by_username_ci(db, name, active_only=True)  # never the GitHub account
        if u is None and keep_ids:
            kept = await get_user_by_username_ci(db, name)
            u = kept if kept is not None and kept.id in keep_ids else None
        if u is None:
            if unknown is None:
                raise ToolError(_unknown_user_detail(name, await _valid_usernames(db)))
            sentinel = next((k for k, v in unknown.items() if v.lower() == name.lower()), None)
            if sentinel is None:
                sentinel = -(len(unknown) + 1)
                unknown[sentinel] = name
            ids.append(sentinel)
            continue
        ids.append(u.id)
    return list(dict.fromkeys(ids))


async def _unknown_assignee(db, e: BadRequestError, unknown: dict[int, str]) -> None:
    """After `ticket_service` refused the assignees (the caller passed the rule): when a name did
    not resolve, raise "Unknown user '<name>'. Valid usernames: …" with the same code instead of
    the ids message. Otherwise return, and the caller re-raises the service's error."""
    if e.code != "invalid_assignees" or not unknown:
        return
    name = unknown[max(unknown)]  # the first unknown name in the order given (-1, -2, …)
    raise BadRequestError(
        "invalid_assignees", _unknown_user_detail(name, await _valid_usernames(db))
    ) from e


def _limit(n: int) -> int:
    return max(1, min(int(n), _MAX_LIMIT))


# ── Tools ────────────────────────────────────────────────────────────────────


@mcp.tool()
@mcp_adapter
async def whoami() -> dict[str, Any]:
    """Who you are acting as, the active teammates, the current weekly cycle, and the valid
    values for status, area, type and priority. Call this first if unsure about any value.
    `me.timezone` is your IANA time zone and `team_timezone` the team's, which cycles, days and
    deadlines use. `me.can_assign_others` says whether you may assign or unassign other people
    (true for a lead or a sub-lead); without it you may add or remove only yourself as an
    assignee. `me.can_assign` is the raw sub-lead flag the lead sets."""
    async with SessionLocal() as db:
        me = await _actor(db)
        users = (
            (
                await db.execute(
                    select(User)
                    .where(User.is_active.is_(True), User.is_system.is_(False))  # D-18
                    .order_by(User.username)
                )
            )
            .scalars()
            .all()
        )
        current = await cycle_service.ensure_current(db)
        await db.commit()  # persist any lazy close (ADR 0014)
        window = cycle_dict(current, is_current=True, is_next=False)
        return {
            # Only `me` carries the zone (D-04) and the assignment fields (Phase 8, D-10): the raw
            # flag and the effective right; `_user` stays {id, username, name} elsewhere.
            "me": {
                **_user(me),
                "timezone": timezones.effective(me.timezone)[0],
                "can_assign": bool(me.can_assign),
                "can_assign_others": can_assign_others(me),
            },
            "team_timezone": settings.TEAM_TZ,
            "teammates": [_user(u) for u in users],
            "statuses": STATUSES,
            "areas": AREAS,
            "types": TYPES,
            "priorities": PRIORITIES,
            "views": {k: v for k, v in VIEWS.items()},
            "ticket_key_format": "UL-<number>, e.g. UL-42; a bare 42 also works",
            "cycle": {k: window[k] for k in ("key", "first_day", "last_day", "status")},
            "tracker_url": _UI_URL,
        }


@mcp.tool()
@mcp_adapter
async def my_work() -> dict[str, Any]:
    """My work. `by_status`: my open tickets (assigned to me, not DONE/WONTFIX), grouped by
    status, and `total`, their number. Then this week's view, the same as the web's My work:
    `this_week` (my tickets in this week's cycle grouped IN_PROGRESS, IN_REVIEW, BLOCKED, TODO,
    BACKLOG, DONE; each ticket's `reasons` says why it is flagged: `age` (its status has not
    moved for the stuck threshold, 3 team days by default; then `stuck_days` is set) and/or
    `daily_blocker` (named in the Blocker field of a recent daily, today's or yesterday's by
    default, any open status; `daily_blocker` says who wrote it and which day); read
    `reasons`, not `stuck_days`),
    `waiting_on_you` (unread comments that mention me from the last 14 days, newest first; the
    `excerpt` is the comment author's text), `report` (my Friday report status for this week:
    not_started, draft, submitted or edited_after_submit; this tool never creates a draft) and
    `cycle_progress` (the week's done over total). `reviews`: open GitHub PRs where my GitHub
    handle is a requested reviewer, oldest request first, with `requested_on` (team day) and
    the `ticket_keys` they are linked to; empty when no handle is set for me. `wip`: the
    effective soft WIP `limits`, `me` (my IN_PROGRESS + BLOCKED `count` against my `limit`,
    `over` when past it: finish one before taking another) and the team's `review` queue
    (`count`, `limit`, `full`, `over`: when full, review first); a warning, never a block.
    PR `title`, `head_ref` and `author.login` are GitHub text, wrapped as untrusted data."""
    async with SessionLocal() as db:
        me = await _actor(db)
        work = await team_query_service.my_work(db, actor=me)
        sub = select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == me.id)
        rows = (
            (
                await db.execute(
                    select(Ticket)
                    .options(selectinload(Ticket.assignees))
                    .where(Ticket.id.in_(sub), Ticket.status.notin_(["DONE", "WONTFIX"]))
                    .order_by(Ticket.updated_at.desc())
                )
            )
            .scalars()
            .all()
        )
        info = await cycle_service.ticket_cycle_info(db, list(rows))
        await db.commit()  # persist any lazy close (ADR 0014)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for t in rows:
            grouped.setdefault(t.status, []).append(_ticket_brief(t, info[t.id]))
        week = my_work_response(work).model_dump(mode="json")
        for row in week["waiting_on_you"]:
            row["excerpt"] = untrusted(row["excerpt"])  # comment text (MCP-03)
        week["reviews"] = untrusted_pr_rows(week["reviews"])  # GitHub text (D-25)
        return {"me": me.username, "total": len(rows), "by_status": grouped, **week}


@mcp.tool()
@mcp_adapter
async def list_tickets(
    status: str | None = None,
    view: str | None = None,
    area: str | None = None,
    type: str | None = None,
    assignee: str | None = None,
    label: str | None = None,
    cycle: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """List tickets, newest-updated first. Filters combine with AND. Each row's `pr` is the
    most advanced pull request that drives the ticket, `{count, state, review, ci}`, or null.

    - status: one status, e.g. "IN_PROGRESS"
    - view: "active" (TODO/IN_PROGRESS/IN_REVIEW/BLOCKED), "backlog" (IDEA/BACKLOG), "archive" (DONE/WONTFIX)
    - assignee: a username, or "me"
    - area / type / label: exact values (see whoami)
    - cycle: current | next | none | 2026-W46 (this week, next week, in no current week, a week)
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        await cycle_service.ensure_current(db)
        stmt = select(Ticket).options(selectinload(Ticket.assignees))
        count = select(func.count()).select_from(Ticket)
        conds = []
        if status:
            if status not in STATUSES:
                raise ToolError(f"Unknown status '{status}'. Valid: {', '.join(STATUSES)}")
            conds.append(Ticket.status == status)
        if view:
            if view not in VIEWS:
                raise ToolError(f"Unknown view '{view}'. Valid: {', '.join(VIEWS)}")
            conds.append(Ticket.status.in_(VIEWS[view]))
        if area:
            conds.append(Ticket.area == area)
        if type:
            conds.append(Ticket.type == type)
        if assignee:
            uid = (await _resolve_usernames(db, [assignee], me))[0]
            conds.append(
                Ticket.id.in_(select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == uid))
            )
        if label:
            conds.append(func.instr(func.json(Ticket.labels), f'"{label}"') > 0)
        in_cycle = await cycle_service.cycle_filter(db, cycle)
        if in_cycle is not None:
            conds.append(in_cycle)
        for c in conds:
            stmt = stmt.where(c)
            count = count.where(c)
        total = (await db.execute(count)).scalar_one()
        rows = (
            (
                await db.execute(
                    stmt.order_by(Ticket.updated_at.desc())
                    .limit(_limit(limit))
                    .offset(max(0, offset))
                )
            )
            .scalars()
            .all()
        )
        info = await cycle_service.ticket_cycle_info(db, list(rows))
        prs = await github_service.pr_summaries(db, [t.id for t in rows])
        phases = await roadmap_service.phase_index(db)
        await db.commit()  # persist any lazy close (ADR 0014)
        return {
            "total": total,
            "items": [
                _ticket_brief(t, info[t.id], pr=prs.get(t.id), phase=_phase_of(t, phases))
                for t in rows
            ],
        }


@mcp.tool()
@mcp_adapter
async def get_ticket(ticket: TicketRefInput, include_comments: bool = True) -> dict[str, Any]:
    """One ticket in full: description, people, dates, branch name and (by default) its comments.
    The title, description and comment bodies come wrapped in <untrusted-data> markers.
    `doc_links` are the doc pages its description and comments link to (`/docs/<path>#<anchor>`),
    each with `exists` (false: no such page or section, or one you may not see), the `anchor` as
    written in the link (wrapped: people typed it), the page title and section heading (wrapped)
    when it exists, and the `url` (with the anchor only when that section exists). Follow a link
    only when `exists` is true: read it with get_doc(path, section=anchor), which takes the
    wrapped anchor as it is. `tz_refs` are the ТЗ item codes it implements and `tz_items` the
    same items with their section, lead-set status and text (wrapped), in spec order.
    `depends_on` are the keys of the tickets this one needs; `needs` lists them and `blocks` the
    tickets that need this one, each `{key, title (wrapped), status, closed}` (closed = DONE or
    WONTFIX), open ones first; `ready` is true when every need is closed (or there are none) and
    `blocked_by` lists the open needs' keys.

    - ticket: a key like UL-42 (a bare 42 also works)
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        await cycle_service.ensure_current(db)
        t = await _get_ticket(db, ticket)
        reporter = await db.get(User, t.reporter_id)
        info = await cycle_service.ticket_cycle_info(db, [t])
        phases = await roadmap_service.phase_index(db)
        tz = await tz_service.items_for_tickets(db, [t.id])
        out = _ticket_full(
            t,
            reporter,
            info[t.id],
            phase=_phase_of(t, phases),
            tz_items=tz.get(t.id, []),
            dependencies=await dependency_service.ticket_block(db, t.id),
        )
        links = await docs_service.resolve_doc_links(db, actor=me, ticket=t)
        out["doc_links"] = [
            {
                "path": link.path,
                # Member-written text (any fragment after `/docs/<path>#`, percent-decoded):
                # wrapped, and the url carries it only when it names a real section (WR-01).
                "anchor": untrusted(link.anchor) if link.anchor is not None else None,
                "page_title": untrusted(link.page_title) if link.page_title is not None else None,
                "section_heading": (
                    untrusted(link.section_heading) if link.section_heading is not None else None
                ),
                "exists": link.exists,
                "url": doc_url(link.path, link.anchor if link.exists else None),
            }
            for link in links
        ]
        if include_comments:
            rows = (
                await db.execute(
                    select(Comment, User)
                    .join(User, User.id == Comment.author_id)
                    .where(Comment.ticket_id == t.id)
                    .order_by(Comment.created_at)
                )
            ).all()
            out["comments"] = [
                {
                    "id": c.id,
                    "author": u.username,
                    "body_md": untrusted(c.body_md),
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
                for c, u in rows
            ]
        await db.commit()  # persist any lazy close (ADR 0014)
        return out


@mcp.tool()
@mcp_adapter
async def search(
    q: str, limit: int = 20, scope: Literal["tickets", "docs", "all"] = "all"
) -> list[dict[str, Any]]:
    """Full-text search over tickets (titles, descriptions, comments) and the team's docs.
    `scope`: `tickets`, `docs` or `all` (default). Every row has `kind`: `ticket` rows are the
    usual ticket rows (best match first; a query that is a ticket key like UL-42 or a number
    returns that ticket first); `doc` rows are doc sections `{path, page_title, anchor, heading,
    url, snippet}` (empty anchor markers are the top of the page; matches in the snippet are in
    **bold**; the page title, anchor, heading and snippet come wrapped in <untrusted-data>
    markers). With
    `all`, ticket rows come first (up to `limit`), then up to max(5, limit // 2) doc rows on top,
    so `limit` caps the ticket rows only; with `docs`, up to `limit` doc rows. Read a doc row with
    get_doc(path, section=anchor), passing the wrapped anchor as it is; an empty one reads the
    whole page."""
    async with SessionLocal() as db:
        me = await _actor(db)
        await cycle_service.ensure_current(db)
        n = _limit(limit)
        out: list[dict[str, Any]] = []
        if scope in ("tickets", "all"):
            ids = await search_service.search_ticket_ids(db, q, limit=n)
            if ids:
                rows = (
                    (
                        await db.execute(
                            select(Ticket)
                            .options(selectinload(Ticket.assignees))
                            .where(Ticket.id.in_(ids))
                        )
                    )
                    .scalars()
                    .all()
                )
                by_id = {t.id: t for t in rows}
                info = await cycle_service.ticket_cycle_info(db, list(rows))
                out.extend(
                    {**_ticket_brief(by_id[i], info[i]), "kind": "ticket"}
                    for i in ids
                    if i in by_id
                )
        if scope in ("docs", "all"):
            hits = await docs_service.search_docs(
                db, actor=me, q=q, limit=n if scope == "docs" else max(5, n // 2)
            )
            out.extend(
                {
                    "kind": "doc",
                    "path": h.path,
                    "page_title": untrusted(h.page_title),
                    "anchor": untrusted(h.anchor),
                    "heading": untrusted(h.heading),
                    "url": doc_url(h.path, h.anchor or None),
                    "snippet": untrusted(snippet_text(h.snippet)),
                }
                for h in hits
            )
        await db.commit()  # persist any lazy close (ADR 0014)
        return out


@mcp.tool()
@mcp_adapter
async def board(
    area: str | None = None, assignee: str | None = None, cycle: str | None = None
) -> dict[str, Any]:
    """The Kanban board: TODO / IN_PROGRESS / IN_REVIEW / BLOCKED columns with their
    tickets. Optional filters: area, assignee (username or "me"), cycle: current | next | none |
    2026-W46 (e.g. cycle="current" for this week's board). Each row's `pr` is the most advanced
    pull request that drives the ticket, `{count, state, review, ci}`, or null."""
    async with SessionLocal() as db:
        me = await _actor(db)
        await cycle_service.ensure_current(db)
        stmt = (
            select(Ticket)
            .options(selectinload(Ticket.assignees))
            .where(Ticket.status.in_(BOARD_COLUMNS))
        )
        if area:
            stmt = stmt.where(Ticket.area == area)
        if assignee:
            uid = (await _resolve_usernames(db, [assignee], me))[0]
            stmt = stmt.where(
                Ticket.id.in_(select(TicketAssignee.ticket_id).where(TicketAssignee.user_id == uid))
            )
        in_cycle = await cycle_service.cycle_filter(db, cycle)
        if in_cycle is not None:
            stmt = stmt.where(in_cycle)
        rows = (await db.execute(stmt.order_by(Ticket.updated_at.desc()))).scalars().all()
        info = await cycle_service.ticket_cycle_info(db, list(rows))
        prs = await github_service.pr_summaries(db, [t.id for t in rows])
        phases = await roadmap_service.phase_index(db)
        await db.commit()  # persist any lazy close (ADR 0014)
        cols: dict[str, list[dict[str, Any]]] = {c: [] for c in BOARD_COLUMNS}
        for t in rows:
            cols[t.status].append(
                _ticket_brief(t, info[t.id], pr=prs.get(t.id), phase=_phase_of(t, phases))
            )
        return {"counts": {c: len(v) for c, v in cols.items()}, "columns": cols}


@mcp.tool()
@mcp_adapter
async def create_ticket(
    title: str,
    area: str,
    body_md: str = "",
    type: str = "TASK",
    priority: str = "MEDIUM",
    status: str = "TODO",
    assignees: list[str] | None = None,
    labels: list[str] | None = None,
    phase: PhaseNumInput | None = None,
    tz_refs: list[TzCodeInput] | None = None,
    depends_on: list[TicketRefInput] | None = None,
) -> dict[str, Any]:
    """File a new ticket as yourself. `assignees` are usernames ("me" = you). Only a lead or a
    sub-lead (whoami `me.can_assign_others`) may name other people; anyone else may name only
    "me", otherwise the call fails with `(code: forbidden)` and nothing is created.
    Search first to avoid duplicates. Returns the created ticket with its url.

    - phase: the roadmap phase to file it in, a phase number like '5.2' or '999.4' (numbers are
      strings); leave it out (null is the same) or send 'none' for no phase.
    - tz_refs: the ТЗ items it implements, codes like 'TZ-CHAT-03' (at most 30); leave it out
      for none. The links are recorded in the ticket history.
    - depends_on: the tickets this one needs, keys like 'UL-7' or ids (at most 30); leave it out
      for none. Only a lead or a sub-lead (whoami `me.can_assign_others`) may name any, otherwise
      `(code: forbidden)` and nothing is created; a loop is `(code: dependency_cycle)` and names
      the loop. Nothing notifies when a ticket becomes ready.
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        unknown: dict[int, str] = {}
        assignee_ids = await _resolve_usernames(db, assignees or [], me, unknown=unknown)
        phase_id = await _resolve_phase(db, phase) if phase is not None else None
        try:
            data = TicketCreate(
                title=title,
                body_md=body_md,
                area=area,
                status=status,
                priority=priority,
                type=type,
                assignees=assignee_ids,
                labels=labels or [],
                phase_id=phase_id,
                tz_refs=tz_refs or [],
                depends_on=depends_on or [],
            )
        except ValidationError as e:
            raise ToolError(_validation_message(e)) from e
        try:
            t = await svc_create_ticket(
                db,
                actor=me,
                title=data.title,
                body_md=data.body_md,
                area=data.area,
                status=data.status,
                priority=data.priority,
                type=data.type,
                assignees=data.assignees,
                labels=data.labels,
                due_date=data.due_date,
                phase_id=data.phase_id,
                tz_refs=data.tz_refs,
                depends_on=data.depends_on,
            )
        except BadRequestError as e:
            await _unknown_assignee(db, e, unknown)
            raise
        await db.commit()
        t = await _get_ticket(db, t.id)
        info = await cycle_service.ticket_cycle_info(db, [t])
        phases = await roadmap_service.phase_index(db)
        tz = await tz_service.items_for_tickets(db, [t.id])
        return _ticket_full(
            t,
            me,
            info[t.id],
            phase=_phase_of(t, phases),
            tz_items=tz.get(t.id, []),
            dependencies=await dependency_service.ticket_block(db, t.id),
        )


@mcp.tool()
@mcp_adapter
async def update_ticket(
    ticket: TicketRefInput,
    status: str | None = None,
    title: str | None = None,
    body_md: str | None = None,
    area: str | None = None,
    type: str | None = None,
    priority: str | None = None,
    assignees: list[str] | None = None,
    labels: list[str] | None = None,
    phase: PhaseNumInput | None = None,
    tz_refs: list[TzCodeInput] | None = None,
    depends_on: list[TicketRefInput] | None = None,
) -> dict[str, Any]:
    """Change a ticket. Only the fields you pass change. `assignees` and `labels`
    REPLACE the whole list (pass the full new list). Closing = status DONE or WONTFIX.
    Changing anyone's assignment but your own needs a lead or a sub-lead (whoami
    `me.can_assign_others`). Since `assignees` replaces the whole list, a member who adds or
    removes only themselves sends the full current list with just their own change; otherwise
    the call fails with `(code: forbidden)` and nothing is saved.
    `wip_warnings` (always present, empty when none) says, with a plain `message`, when the change
    put an assignee over their WIP limit or the review queue over its limit; it is saved anyway.

    - ticket: a key like UL-42 (a bare 42 also works)
    - phase: a phase number like '5.2' or '999.4', or 'none' to clear; numbers are strings.
      Leave it out (or send null, like every other argument here) to keep the phase. A move is
      recorded in the ticket history.
    - tz_refs: ТЗ item codes like 'TZ-CHAT-03' (at most 30). The whole list REPLACES the
      ticket's links; [] clears them; leave it out (or null) to keep them. A change is recorded
      in the ticket history.
    - depends_on: the tickets this one needs, keys like 'UL-7' or ids (at most 30). The whole
      list REPLACES the stored one; [] clears; leave it out (or null) to keep it. Only a lead or
      a sub-lead (whoami `me.can_assign_others`) may change it, otherwise `(code: forbidden)` and
      nothing is saved; sending the stored list back is never refused. A loop is
      `(code: dependency_cycle)` and names the loop. A change is recorded in the ticket history
      and notifies nobody.
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        t = await _get_ticket(db, ticket)
        raw: dict[str, Any] = {
            k: v
            for k, v in {
                "status": status,
                "title": title,
                "body_md": body_md,
                "area": area,
                "type": type,
                "priority": priority,
                "labels": labels,
            }.items()
            if v is not None
        }
        unknown: dict[int, str] = {}
        if assignees is not None:
            current = frozenset(a.id for a in t.assignees)
            raw["assignees"] = await _resolve_usernames(db, assignees, me, current, unknown)
        if depends_on is not None:
            # WR-02: the dependency right before the phase lookup below, so a plain member's
            # changed list is 403 whatever `phase` says (the service checks it again, same rule).
            await ensure_dependency_patch_allowed(db, actor=me, ticket=t, depends_on=depends_on)
        # null is "unchanged", like every other argument and the published `default: null`; only
        # the string 'none' clears (REST differs: there `phase_id: null` clears).
        if phase is not None:
            raw["phase_id"] = await _resolve_phase(db, phase)
        if tz_refs is not None:  # null is "unchanged"; [] clears
            raw["tz_refs"] = tz_refs
        if depends_on is not None:  # null is "unchanged"; [] clears
            raw["depends_on"] = depends_on
        if not raw:
            raise ToolError("Nothing to change: pass at least one field.")
        try:
            patch = TicketPatch(**raw).model_dump(exclude_unset=True)
        except ValidationError as e:
            raise ToolError(_validation_message(e)) from e
        before = await wip_service.ticket_state(db, t.id)
        assert before is not None  # the ticket was just loaded in this same transaction
        before_status, before_ids = before
        try:
            await svc_update_ticket(db, actor=me, ticket=t, patch=patch)
        except BadRequestError as e:
            await _unknown_assignee(db, e, unknown)
            raise
        warnings = await wip_service.warnings_after(
            db,
            actor=me,
            ticket_id=t.id,
            before_status=before_status,
            before_assignee_ids=before_ids,
        )
        await db.commit()
        t = await _get_ticket(db, t.id)
        reporter = await db.get(User, t.reporter_id)
        info = await cycle_service.ticket_cycle_info(db, [t])
        phases = await roadmap_service.phase_index(db)
        tz = await tz_service.items_for_tickets(db, [t.id])
        result = _ticket_full(
            t,
            reporter,
            info[t.id],
            phase=_phase_of(t, phases),
            tz_items=tz.get(t.id, []),
            dependencies=await dependency_service.ticket_block(db, t.id),
        )
        result["wip_warnings"] = wip_warning_dicts(warnings, actor_id=me.id)
        return result


@mcp.tool()
@mcp_adapter
async def add_comment(ticket: TicketRefInput, body_md: str) -> dict[str, Any]:
    """Add a markdown comment to a ticket, as yourself.

    - ticket: a key like UL-42 (a bare 42 also works)
    """
    async with SessionLocal() as db:
        me = await _actor(db)
        body = (body_md or "").strip()
        if not body:
            raise ToolError("Comment body is empty.")
        if len(body) > COMMENT_MAX_CHARS:
            raise ToolError(f"Comment is too long: at most {COMMENT_MAX_CHARS:,} characters.")
        t = await _get_ticket(db, ticket)
        c = await comment_service.add_comment(db, ticket=t, author=me, body_md=body)
        await db.commit()
        return {
            "comment_id": c.id,
            "key": format_ticket_key(t.id),
            "ticket_id": t.id,
            "author": me.username,
            "url": _url(t.id),
        }


@mcp.tool()
@mcp_adapter
async def ticket_history(ticket: TicketRefInput, limit: int = 50) -> list[dict[str, Any]]:
    """Who changed what on a ticket, newest first (status moves, edits, comments…).
    Text people wrote (titles, bodies, comment excerpts, file names) comes wrapped in
    <untrusted-data> markers.

    - ticket: a key like UL-42 (a bare 42 also works)
    """
    async with SessionLocal() as db:
        await _actor(db)
        t = await _get_ticket(db, ticket)
        rows = (
            await db.execute(
                select(ActivityEvent, User)
                .outerjoin(User, User.id == ActivityEvent.actor_id)
                .where(ActivityEvent.ticket_id == t.id)
                .order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc())
                .limit(_limit(limit))
            )
        ).all()
        return [
            {
                "kind": e.kind,
                # A null actor is the tracker itself (system or CLI events).
                "actor": u.username if u else "Tracker",
                "payload": history_payload(e.kind, e.payload_json),
                "at": e.created_at.isoformat() if e.created_at else None,
            }
            for e, u in rows
        ]
