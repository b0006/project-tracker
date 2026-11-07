"""MCP server: lets any MCP client (Cline, Roo, OpenCode, Zed, Continue, Claude Code…)
read and work the tracker over the Model Context Protocol.

Mounted at `/mcp` by main.py; transport is streamable HTTP.

Auth reuses the tracker's own API tokens (Settings → API tokens). A client sends
`Authorization: Bearer skut_…`, or uses the `/mcp/t/<token>/` URL form for clients
that have no header field. **Every write is attributed to the token's owner.** There
is no shared bot user and no fallback identity: no valid token, no access.

There are no delete tools. Every change goes through the same services as the REST
API, so it lands in the activity log and fans out notifications like a UI edit does.

⚠ Starlette does NOT run a mounted sub-app's lifespan. main.py's lifespan must enter
`mcp.session_manager.run()`, or every request fails with "Task group is not
initialized". Do not "clean that up".
"""

from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as _SdkToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import selectinload

from .api.v1.search import _fts_escape
from .core.config import settings
from .core.db import SessionLocal
from .core.deps import touch_api_token, utcnow
from .core.enums import AREAS, PRIORITIES, STATUSES, TYPES, VIEWS
from .core.errors import AppError, NotFoundError
from .core.security import hash_api_token
from .models import ActivityEvent, ApiToken, Comment, Ticket, TicketAssignee, User
from .schemas.ticket import TicketCreate, TicketPatch
from .services import user_service
from .services.authz import require_lead
from .services.event_logger import log_event
from .services.ticket_service import create_ticket as svc_create_ticket
from .services.ticket_service import update_ticket as svc_update_ticket
from .services.user_service import get_user_by_username_ci

_API_URL = settings.PUBLIC_API_URL.rstrip("/")
_UI_URL = settings.PUBLIC_UI_URL.rstrip("/")
_ALLOWED_HOSTS = [h.strip() for h in settings.MCP_ALLOWED_HOSTS.split(",") if h.strip()]
_ALLOWED_ORIGINS = [o.strip() for o in settings.MCP_ALLOWED_ORIGINS.split(",") if o.strip()]

# Board columns, in display order.
BOARD_COLUMNS = ["TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED"]
_MAX_LIMIT = 200


class ToolError(_SdkToolError):
    """A user-facing tool error. Subclasses the SDK's ToolError so the message reaches
    the model (any other exception is masked as a bare "Error executing tool <name>")."""


def mcp_adapter[**P, R](fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """The one AppError → ToolError translation for every tool (D-07, D-31). Services raise
    AppError with a stable code; the model sees `<detail> (code: <code>)`. Anything else stays
    masked by the SDK. `functools.wraps` keeps the signature, so the tool schema is unchanged."""

    @functools.wraps(fn)
    async def inner(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await fn(*args, **kwargs)
        except AppError as e:
            raise ToolError(f"{e.detail} (code: {e.code})") from e

    return inner


# ── Auth ─────────────────────────────────────────────────────────────────────


class ApiTokenVerifier(TokenVerifier):
    """Bearer = the tracker's own `skut_` API token. client_id = the owner's user id."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token.startswith("skut_"):
            return None
        async with SessionLocal() as db:
            row = (
                await db.execute(
                    select(ApiToken).where(
                        ApiToken.token_hash == hash_api_token(token), ApiToken.revoked_at.is_(None)
                    )
                )
            ).scalar_one_or_none()
            if not row:
                return None
            user = await db.get(User, row.user_id)
            if not user or not user.is_active:
                return None
            if touch_api_token(row, utcnow()):
                await db.commit()
            return AccessToken(token=token, client_id=str(user.id), scopes=["tracker"])


def _token_user_id() -> int | None:
    """User id of the verified token on this request (None outside a request).
    Tests monkeypatch this."""
    try:
        tok = get_access_token()
    except Exception:
        return None
    if tok and tok.client_id and tok.client_id.isdigit():
        return int(tok.client_id)
    return None


async def _actor(db) -> User:
    uid = _token_user_id()
    user = await db.get(User, uid) if uid is not None else None
    if user is None or not user.is_active:
        raise ToolError(
            "Not authenticated: use a valid personal API token (Settings → API tokens)."
        )
    if user.must_change_password:
        # D-14: a pending user can do nothing over MCP until they set their own password.
        raise ToolError(
            "Password change required: sign in to the web UI and set your own password first. "
            "(code: password_change_required)"
        )
    return user


# ── Serialisers ──────────────────────────────────────────────────────────────


def _url(ticket_id: int) -> str:
    return f"{_UI_URL}/tickets/{ticket_id}"


def _user(u: User) -> dict[str, Any]:
    return {"id": u.id, "username": u.username, "name": u.name}


def _ticket_brief(t: Ticket) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "status": t.status,
        "area": t.area,
        "type": t.type,
        "priority": t.priority,
        "labels": t.labels,
        "assignees": [u.username for u in (t.assignees or [])],
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        "url": _url(t.id),
    }


def _ticket_full(t: Ticket, reporter: User | None) -> dict[str, Any]:
    d = _ticket_brief(t)
    d.update(
        {
            "body_md": t.body_md,
            "reporter": reporter.username if reporter else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        }
    )
    return d


def _validation_message(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors())


# ── Helpers ──────────────────────────────────────────────────────────────────


async def _get_ticket(db, ticket_id: int) -> Ticket:
    t = (
        await db.execute(
            select(Ticket).options(selectinload(Ticket.assignees)).where(Ticket.id == ticket_id)
        )
    ).scalar_one_or_none()
    if t is None:
        raise ToolError(f"Ticket {ticket_id} not found.")
    return t


async def _resolve_usernames(db, usernames: list[str], actor: User) -> list[int]:
    """Usernames → active user ids. 'me' means the caller. Unknown names are an error,
    listing the valid ones, so the model can correct itself."""
    ids: list[int] = []
    wanted = [u.strip() for u in usernames if u and u.strip()]
    for name in wanted:
        if name.lower() == "me":
            ids.append(actor.id)
            continue
        u = await get_user_by_username_ci(db, name, active_only=True)
        if u is None:
            valid = (
                (
                    await db.execute(
                        select(User.username)
                        .where(User.is_active.is_(True))
                        .order_by(User.username)
                    )
                )
                .scalars()
                .all()
            )
            raise ToolError(f"Unknown user '{name}'. Valid usernames: {', '.join(valid)}")
        ids.append(u.id)
    return list(dict.fromkeys(ids))


def _limit(n: int) -> int:
    return max(1, min(int(n), _MAX_LIMIT))


# ── Server ───────────────────────────────────────────────────────────────────

mcp = MCPServer(
    "project-tracker",
    instructions=(
        "The team's task tracker. Tickets have: status (BACKLOG → TODO → IN_PROGRESS → "
        "IN_REVIEW → DONE, plus IDEA, BLOCKED, WONTFIX), area, type, priority, labels and assignees "
        "(usernames). You act as the person whose token you use, and every change "
        "shows in the ticket history under their name.\n\n"
        "Start with whoami (valid values and teammates) or my_work. Use board for "
        "'what is the team doing'. Before filing a new ticket, search for duplicates. "
        "Nothing can be deleted: to close a ticket, set status DONE or WONTFIX. "
        "Always give the user the ticket url you get back."
    ),
    token_verifier=ApiTokenVerifier(),
    auth=AuthSettings(
        issuer_url=_API_URL,
        resource_server_url=f"{_API_URL}/mcp",
        required_scopes=["tracker"],
        # Tokens are opaque per-tracker `skut_` keys checked by ApiTokenVerifier;
        # there is no audience claim to validate.
        validate_token_resource=False,
    ),
)


@mcp.tool()
async def whoami() -> dict[str, Any]:
    """Who you are acting as, the active teammates, and the valid values for
    status, area, type and priority. Call this first if unsure about any value."""
    async with SessionLocal() as db:
        me = await _actor(db)
        users = (
            (await db.execute(select(User).where(User.is_active.is_(True)).order_by(User.username)))
            .scalars()
            .all()
        )
        return {
            "me": _user(me),
            "teammates": [_user(u) for u in users],
            "statuses": STATUSES,
            "areas": AREAS,
            "types": TYPES,
            "priorities": PRIORITIES,
            "views": {k: v for k, v in VIEWS.items()},
            "tracker_url": _UI_URL,
        }


@mcp.tool()
async def my_work() -> dict[str, Any]:
    """My open tickets (assigned to me, not DONE/WONTFIX), grouped by status."""
    async with SessionLocal() as db:
        me = await _actor(db)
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
        grouped: dict[str, list[dict[str, Any]]] = {}
        for t in rows:
            grouped.setdefault(t.status, []).append(_ticket_brief(t))
        return {"me": me.username, "total": len(rows), "by_status": grouped}


@mcp.tool()
async def list_tickets(
    status: str | None = None,
    view: str | None = None,
    area: str | None = None,
    type: str | None = None,
    assignee: str | None = None,
    label: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """List tickets, newest-updated first. Filters combine with AND.

    - status: one status, e.g. "IN_PROGRESS"
    - view: "active" (TODO/IN_PROGRESS/IN_REVIEW/BLOCKED), "backlog" (IDEA/BACKLOG), "archive" (DONE/WONTFIX)
    - assignee: a username, or "me"
    - area / type / label: exact values (see whoami)
    """
    async with SessionLocal() as db:
        me = await _actor(db)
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
        return {"total": total, "items": [_ticket_brief(t) for t in rows]}


@mcp.tool()
async def get_ticket(ticket_id: int, include_comments: bool = True) -> dict[str, Any]:
    """One ticket in full: description, people, dates and (by default) its comments."""
    async with SessionLocal() as db:
        await _actor(db)
        t = await _get_ticket(db, ticket_id)
        reporter = await db.get(User, t.reporter_id)
        out = _ticket_full(t, reporter)
        if include_comments:
            rows = (
                await db.execute(
                    select(Comment, User)
                    .join(User, User.id == Comment.author_id)
                    .where(Comment.ticket_id == ticket_id)
                    .order_by(Comment.created_at)
                )
            ).all()
            out["comments"] = [
                {
                    "id": c.id,
                    "author": u.username,
                    "body_md": c.body_md,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
                for c, u in rows
            ]
        return out


@mcp.tool()
async def search(q: str, limit: int = 20) -> list[dict[str, Any]]:
    """Full-text search over ticket titles, descriptions and comments.
    Returns matching tickets (deduplicated), best match first."""
    async with SessionLocal() as db:
        await _actor(db)
        match = _fts_escape(q)
        if not match:
            return []
        lim = _limit(limit)
        ids_sql = text(
            """
            SELECT ticket_id, MIN(rank) AS rank FROM (
              SELECT t.id AS ticket_id, bm25(tickets_fts) AS rank
              FROM tickets_fts JOIN tickets t ON t.id = tickets_fts.rowid
              WHERE tickets_fts MATCH :q
              UNION ALL
              SELECT c.ticket_id AS ticket_id, bm25(comments_fts) AS rank
              FROM comments_fts JOIN comments c ON c.id = comments_fts.rowid
              WHERE comments_fts MATCH :q
            ) GROUP BY ticket_id ORDER BY rank LIMIT :limit
            """
        )
        ids = [r[0] for r in (await db.execute(ids_sql, {"q": match, "limit": lim})).all()]
        if not ids:
            return []
        rows = (
            (
                await db.execute(
                    select(Ticket).options(selectinload(Ticket.assignees)).where(Ticket.id.in_(ids))
                )
            )
            .scalars()
            .all()
        )
        by_id = {t.id: t for t in rows}
        return [_ticket_brief(by_id[i]) for i in ids if i in by_id]


@mcp.tool()
async def board(area: str | None = None, assignee: str | None = None) -> dict[str, Any]:
    """The Kanban board: TODO / IN_PROGRESS / IN_REVIEW / BLOCKED columns with their
    tickets. Optional filters: area, assignee (username or "me")."""
    async with SessionLocal() as db:
        me = await _actor(db)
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
        rows = (await db.execute(stmt.order_by(Ticket.updated_at.desc()))).scalars().all()
        cols: dict[str, list[dict[str, Any]]] = {c: [] for c in BOARD_COLUMNS}
        for t in rows:
            cols[t.status].append(_ticket_brief(t))
        return {"counts": {c: len(v) for c, v in cols.items()}, "columns": cols}


@mcp.tool()
async def create_ticket(
    title: str,
    area: str,
    body_md: str = "",
    type: str = "TASK",
    priority: str = "MEDIUM",
    status: str = "TODO",
    assignees: list[str] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    """File a new ticket as yourself. `assignees` are usernames ("me" = you).
    Search first to avoid duplicates. Returns the created ticket with its url."""
    async with SessionLocal() as db:
        me = await _actor(db)
        assignee_ids = await _resolve_usernames(db, assignees or [], me)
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
            )
        except ValidationError as e:
            raise ToolError(_validation_message(e)) from e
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
        )
        await db.commit()
        t = await _get_ticket(db, t.id)
        return _ticket_full(t, me)


@mcp.tool()
async def update_ticket(
    ticket_id: int,
    status: str | None = None,
    title: str | None = None,
    body_md: str | None = None,
    area: str | None = None,
    type: str | None = None,
    priority: str | None = None,
    assignees: list[str] | None = None,
    labels: list[str] | None = None,
) -> dict[str, Any]:
    """Change a ticket. Only the fields you pass change. `assignees` and `labels`
    REPLACE the whole list (pass the full new list). Closing = status DONE or WONTFIX."""
    async with SessionLocal() as db:
        me = await _actor(db)
        t = await _get_ticket(db, ticket_id)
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
        if assignees is not None:
            raw["assignees"] = await _resolve_usernames(db, assignees, me)
        if not raw:
            raise ToolError("Nothing to change: pass at least one field.")
        try:
            patch = TicketPatch(**raw).model_dump(exclude_unset=True)
        except ValidationError as e:
            raise ToolError(_validation_message(e)) from e
        await svc_update_ticket(db, actor=me, ticket=t, patch=patch)
        await db.commit()
        t = await _get_ticket(db, ticket_id)
        reporter = await db.get(User, t.reporter_id)
        return _ticket_full(t, reporter)


@mcp.tool()
async def add_comment(ticket_id: int, body_md: str) -> dict[str, Any]:
    """Add a markdown comment to a ticket, as yourself."""
    body = (body_md or "").strip()
    if not body:
        raise ToolError("Comment body is empty.")
    async with SessionLocal() as db:
        me = await _actor(db)
        t = await _get_ticket(db, ticket_id)
        c = Comment(ticket_id=t.id, author_id=me.id, body_md=body)
        db.add(c)
        await db.flush()
        await log_event(
            db,
            ticket=t,
            actor_id=me.id,
            kind="COMMENT_ADD",
            payload={"comment_id": c.id, "excerpt": body[:120]},
        )
        await db.commit()
        return {"comment_id": c.id, "ticket_id": t.id, "author": me.username, "url": _url(t.id)}


@mcp.tool()
async def ticket_history(ticket_id: int, limit: int = 50) -> list[dict[str, Any]]:
    """Who changed what on a ticket, newest first (status moves, edits, comments…)."""
    async with SessionLocal() as db:
        await _actor(db)
        await _get_ticket(db, ticket_id)
        rows = (
            await db.execute(
                select(ActivityEvent, User)
                .outerjoin(User, User.id == ActivityEvent.actor_id)
                .where(ActivityEvent.ticket_id == ticket_id)
                .order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc())
                .limit(_limit(limit))
            )
        ).all()
        return [
            {
                "kind": e.kind,
                "actor": u.username if u else None,
                "payload": e.payload_json,
                "at": e.created_at.isoformat() if e.created_at else None,
            }
            for e, u in rows
        ]


# ── User management (lead-only) ──────────────────────────────────────────────
# There is deliberately no tool that creates users or resets passwords (D-15): a temporary
# password must never pass through an AI provider. Those stay in the web UI and the CLI.


@mcp.tool()
@mcp_adapter
async def set_user_role(username: str, role: str) -> dict[str, Any]:
    """Lead-only. Make a teammate a "lead" or a "member". The team always keeps at least
    one active lead, so the last lead cannot be demoted."""
    async with SessionLocal() as db:
        me = await _actor(db)
        # The service checks this too; checking before the lookup keeps REST's precedence, so a
        # member gets `forbidden` for an unknown username as well, never `not_found` (ROLE-02).
        require_lead(me)
        target = await get_user_by_username_ci(db, username)
        if target is None:
            raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
        u = await user_service.set_role(db, actor=me, user_id=target.id, role=role)
        await db.commit()
        return _user(u) | {"role": u.role}


def build_mcp_app():
    """The ASGI app main.py mounts. `streamable_http_path="/"` so the mount point
    itself is the endpoint (`/mcp`, not `/mcp/mcp`)."""
    return mcp.streamable_http_app(
        streamable_http_path="/",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=_ALLOWED_HOSTS,
            allowed_origins=_ALLOWED_ORIGINS,
        ),
    )
