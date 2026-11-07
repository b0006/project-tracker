"""Plain-dict shapes the tools return to the model. No DB access, no side effects."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from ..core.config import settings
from ..core.ticket_keys import branch_name, format_ticket_key
from ..models import Ticket, User

_UI_URL = settings.PUBLIC_UI_URL.rstrip("/")


def _url(ticket_id: int) -> str:
    return f"{_UI_URL}/tickets/{format_ticket_key(ticket_id)}"


def _user(u: User) -> dict[str, Any]:
    return {"id": u.id, "username": u.username, "name": u.name}


def _ticket_brief(t: Ticket) -> dict[str, Any]:
    """Key first (D-05): the model names tickets `UL-42`; `id` stays as a secondary field."""
    return {
        "key": format_ticket_key(t.id),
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
            "branch_name": branch_name(t.id, t.title, t.type),
            "reporter": reporter.username if reporter else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        }
    )
    return d


def _validation_message(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors())
