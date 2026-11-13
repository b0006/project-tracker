"""Authorization checks that live in services (D-06), so REST, MCP and the CLI share them.

`SYSTEM` is the CLI operator: someone with a shell on the box. REST and MCP never build it; they
always pass the authenticated `User`.

The ticket assignment rule (Phase 8) is the one row-dependent check here: it needs the ticket's
current assignees, so `ticket_service` runs it after the adapter loaded the ticket and before any
write (D-13).

Ticket dependency links (Phase 9 D-01) follow the same capability: only an actor who may assign
others (SYSTEM, an active lead, a sub-lead) changes them, and `ticket_service` runs the check at
the same point.
"""

from __future__ import annotations

from collections.abc import Iterable

from ..core.errors import ForbiddenError
from ..models import User

ASSIGN_OTHERS_DETAIL = (
    "Only a lead or a sub-lead can assign or unassign other people. "
    "You can add or remove only yourself."
)
DEPENDENCY_DETAIL = "Only a lead or a sub-lead can change dependencies."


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


def can_assign_others(actor: Actor) -> bool:
    """SYSTEM, an active lead, or an active member with `can_assign` (a sub-lead) (D-03).

    The `github` system user is a plain `User` with the flag off, so it is not special-cased.
    """
    if isinstance(actor, SystemActor):
        return True
    return is_lead(actor) or bool(actor.is_active and actor.can_assign)


def ensure_assignment_allowed(actor: Actor, before: Iterable[int], after: Iterable[int]) -> None:
    """D-01: a plain member may add or remove only themselves (D-03: 403 `forbidden`).

    Sets are compared, so an equal list in another order or with duplicates is never refused.
    """
    if can_assign_others(actor):
        return
    changed = set(before) ^ set(after)
    changed.discard(actor.id)
    if changed:
        raise ForbiddenError("forbidden", ASSIGN_OTHERS_DETAIL)


def ensure_dependency_change_allowed(
    actor: Actor, before: Iterable[int], after: Iterable[int]
) -> None:
    """Phase 9 D-01: only SYSTEM, an active lead or a sub-lead may change a ticket's dependency
    links (403 `forbidden`). Links are the first ticket field a plain member cannot change.

    Sets are compared, so an equal list in another order or with duplicates is never refused: a
    plain member's ordinary edit that sends the unchanged list back passes.
    """
    if set(before) == set(after) or can_assign_others(actor):
        return
    raise ForbiddenError("forbidden", DEPENDENCY_DETAIL)
