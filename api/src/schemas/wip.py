"""WIP read shapes (D-05): the effective limits, the team's review queue and each person's WIP.

The limits are always the effective values the server computed, so the UI never hard-codes a
number. `people` lists every active non-system person (0 included); the board names only the
ones that are `over` (D-05). Soft limits: nothing here ever blocks a write.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from ..services.wip_service import WipSnapshot


class WipLimits(BaseModel):
    person: int
    blocked_extra: int
    person_with_blocked: int  # person + blocked_extra: the limit while one ticket is BLOCKED
    review: int


class ReviewWipOut(BaseModel):
    count: int  # IN_REVIEW tickets, team-wide, any cycle
    limit: int
    full: bool  # count >= limit
    over: bool  # count > limit


class PersonWipOut(BaseModel):
    user_id: int
    count: int  # assigned IN_PROGRESS + BLOCKED tickets
    limit: int
    over: bool


class WipResponse(BaseModel):
    limits: WipLimits
    review: ReviewWipOut
    people: list[PersonWipOut]


def wip_response(snapshot: WipSnapshot) -> WipResponse:
    """`GET /wip` from a `wip_service.snapshot`: the effective limits, never hard-coded in the
    UI, the review queue and every person's WIP in roster order."""
    limits = snapshot.limits
    return WipResponse(
        limits=WipLimits(
            person=limits.person,
            blocked_extra=limits.blocked_extra,
            person_with_blocked=limits.person_with_blocked,
            review=limits.review,
        ),
        review=ReviewWipOut(
            count=snapshot.review.count,
            limit=snapshot.review.limit,
            full=snapshot.review.full,
            over=snapshot.review.over,
        ),
        people=[
            PersonWipOut(user_id=p.user_id, count=p.count, limit=p.limit, over=p.over)
            for p in snapshot.people
        ],
    )
