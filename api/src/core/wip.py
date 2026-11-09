"""The WIP rule (D-01..D-04). Pure: no database, no settings, no clock.

Soft limits that only warn, never block: a person holds at most `person` tickets in
IN_PROGRESS plus BLOCKED, one more (`blocked_extra`) while at least one of them is BLOCKED, and
the team's review queue (every IN_REVIEW ticket) holds at most `review`. Nothing in the tracker
refuses a write because of these numbers; they only colour counters and add warning lines.

`core/config.py` takes its startup ranges from the constants below (the one place they live), and
`services/wip_service.py` loads the counts and runs them through `person_state` / `review_state`.
The tests in `tests/test_wip_core.py` pin the rule.
"""

from __future__ import annotations

from dataclasses import dataclass

# Inclusive (min, max) of each limit: the env defaults and the lead's runtime values (D-01a).
PERSON_LIMIT_RANGE = (1, 5)
BLOCKED_EXTRA_RANGE = (0, 3)
REVIEW_LIMIT_RANGE = (1, 20)
# At most this many personal limits in one settings PATCH: the team is nine people, so a longer
# list is a client bug, and an unbounded one could pass SQLite's bound-parameter limit (a 500,
# not a 422). `team_settings_service` enforces it; `schemas/wip.py` publishes it.
MAX_OVERRIDES = 50

# What counts toward a person's WIP (D-02), and what fills the team's review queue (D-03).
WIP_STATUSES = ("IN_PROGRESS", "BLOCKED")
REVIEW_STATUS = "IN_REVIEW"


@dataclass(frozen=True)
class Limits:
    """The effective limits: per person, the extra slot while one is BLOCKED, the review queue."""

    person: int
    blocked_extra: int
    review: int

    @property
    def person_with_blocked(self) -> int:
        """A person's limit while at least one of their tickets is BLOCKED."""
        return self.person + self.blocked_extra


@dataclass(frozen=True)
class PersonWip:
    count: int  # assigned IN_PROGRESS + BLOCKED tickets
    limit: int  # person_limit, plus blocked_extra when one of them is BLOCKED
    over: bool  # count > limit


@dataclass(frozen=True)
class ReviewWip:
    count: int  # IN_REVIEW tickets, team-wide
    limit: int
    full: bool  # count >= limit: "review first"
    over: bool  # count > limit: the counter turns red


def person_state(
    in_progress: int, blocked: int, *, person_limit: int, blocked_extra: int
) -> PersonWip:
    """A person's WIP against their limit (D-02): 2 IN_PROGRESS is 2/1 over, 1 IN_PROGRESS plus
    1 BLOCKED is 2/2 ok, 2 BLOCKED is 2/2 ok (defaults 1 / +1)."""
    count = in_progress + blocked
    limit = person_limit + (blocked_extra if blocked > 0 else 0)
    return PersonWip(count=count, limit=limit, over=count > limit)


def review_state(count: int, limit: int) -> ReviewWip:
    """The team's review queue against its limit (D-03): full at the limit, over past it."""
    return ReviewWip(count=count, limit=limit, full=count >= limit, over=count > limit)
