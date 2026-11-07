"""Authorization checks that live in services (D-06), so REST, MCP and the CLI share them.

`SYSTEM` is the CLI operator: someone with a shell on the box. REST and MCP never build it; they
always pass the authenticated `User`.
"""

from __future__ import annotations

from ..core.errors import ForbiddenError
from ..models import User


class SystemActor:
    """The CLI operator (shell access). Passes every role check."""

    def __repr__(self) -> str:
        return "SYSTEM"


SYSTEM = SystemActor()

Actor = User | SystemActor


def is_lead(user: User | None) -> bool:
    return bool(user is not None and user.is_active and user.role == "lead")


def require_lead(actor: Actor) -> None:
    if isinstance(actor, SystemActor):
        return
    if is_lead(actor):
        return
    raise ForbiddenError()
