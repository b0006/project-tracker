"""User management tools, lead-only (D-05, D-09).

The lead check lives in `user_service`; the tools also check it before looking the user up, so a
member gets `forbidden` for an unknown username too, the same precedence as REST (ROLE-02).

There is deliberately no tool that creates users or resets passwords (D-15): a temporary password
must never pass through an AI provider. Those stay in the web UI and the CLI.
"""

from __future__ import annotations

from typing import Any

from ...core.db import SessionLocal
from ...core.errors import NotFoundError
from ...models import User
from ...services import user_service
from ...services.authz import require_lead
from ..auth import _actor
from ..serializers import _user
from ..server import mcp, mcp_adapter


async def _target(db, username: str) -> User:
    user = await user_service.get_user_by_username_ci(db, username)
    if user is None:
        raise NotFoundError("not_found", f"No user named {username.strip()!r}.")
    return user


@mcp.tool()
@mcp_adapter
async def set_user_role(username: str, role: str) -> dict[str, Any]:
    """Lead-only. Make a teammate a "lead" or a "member". The team always keeps at least
    one active lead, so the last lead cannot be demoted."""
    async with SessionLocal() as db:
        me = await _actor(db)
        require_lead(me)
        target = await _target(db, username)
        u = await user_service.set_role(db, actor=me, user_id=target.id, role=role)
        await db.commit()
        return _user(u) | {"role": u.role}


@mcp.tool()
@mcp_adapter
async def set_user_active(username: str, active: bool) -> dict[str, Any]:
    """Lead-only. Deactivate (active=false) or reactivate (active=true) a teammate.
    Deactivation blocks sign-in and API tokens but keeps all their tickets and history.
    You cannot deactivate yourself or the last active lead."""
    async with SessionLocal() as db:
        me = await _actor(db)
        require_lead(me)
        target = await _target(db, username)
        if active:
            u = await user_service.reactivate_user(db, actor=me, user_id=target.id)
        else:
            u = await user_service.deactivate_user(db, actor=me, user_id=target.id)
        await db.commit()
        return _user(u) | {"active": u.is_active}
