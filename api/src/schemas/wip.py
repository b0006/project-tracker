"""WIP shapes (D-05, D-01a..D-01c): the effective limits, the team's review queue and each
person's WIP, and the lead's runtime settings (`/team/settings`).

The limits are always the effective values the server computed, so the UI never hard-codes a
number. `people` lists every active non-system person (0 included); the board names only the
ones that are `over` (D-05). Soft limits: nothing here ever blocks a write.

The settings PATCH body is loose on purpose (the roadmap's `PhaseNumInput` precedent): every
field takes any JSON value and a non-object body is wrapped into an object, so for any body that
parses as JSON a member is refused with 403 before any 422, and `team_settings_service` checks
each value with `type(v) is int` (no strict int type here: it would answer 422 before the role
check, and a plain `int` would turn `true` into 1). An empty body or malformed JSON is still 422
from FastAPI before the role check (`body: Field required`, `json_invalid`); nothing of the
settings is revealed by it.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema, model_validator

from ..core.wip import (
    BLOCKED_EXTRA_RANGE,
    MAX_OVERRIDES,
    PERSON_LIMIT_RANGE,
    REVIEW_LIMIT_RANGE,
)
from .ticket import TicketResponse

if TYPE_CHECKING:
    from ..core.wip import Limits, PersonWip, ReviewWip
    from ..services.team_settings_service import SettingsView, UserRefView, WipValuesView
    from ..services.wip_service import MyWipView, TeamWipView, WipSnapshot, WipWarningView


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


def wip_limits(limits: Limits) -> WipLimits:
    return WipLimits(
        person=limits.person,
        blocked_extra=limits.blocked_extra,
        person_with_blocked=limits.person_with_blocked,
        review=limits.review,
    )


def review_wip(review: ReviewWip) -> ReviewWipOut:
    return ReviewWipOut(count=review.count, limit=review.limit, full=review.full, over=review.over)


def wip_response(snapshot: WipSnapshot) -> WipResponse:
    """`GET /wip` from a `wip_service.snapshot`: the effective limits, never hard-coded in the
    UI, the review queue and every person's WIP in roster order."""
    return WipResponse(
        limits=wip_limits(snapshot.limits),
        review=review_wip(snapshot.review),
        people=[
            PersonWipOut(user_id=p.user_id, count=p.count, limit=p.limit, over=p.over)
            for p in snapshot.people
        ],
    )


# ── The team views' WIP blocks (D-05): team status and My work ──


class PersonWipState(BaseModel):
    """A person's WIP on the team view and My work: the only per-person number there, nested
    under `wip` (D-05)."""

    count: int  # assigned IN_PROGRESS + BLOCKED tickets
    limit: int  # their limit, plus the blocked extra while one of them is BLOCKED
    over: bool  # count > limit


class TeamWip(BaseModel):
    limits: WipLimits
    review: ReviewWipOut


class MyWip(BaseModel):
    limits: WipLimits
    me: PersonWipState
    review: ReviewWipOut


def person_wip_state(p: PersonWip) -> PersonWipState:
    return PersonWipState(count=p.count, limit=p.limit, over=p.over)


def team_wip(view: TeamWipView) -> TeamWip:
    return TeamWip(limits=wip_limits(view.limits), review=review_wip(view.review))


def my_wip(view: MyWipView) -> MyWip:
    return MyWip(
        limits=wip_limits(view.limits), me=person_wip_state(view.me), review=review_wip(view.review)
    )


# ── Write-time warnings (D-06) ──


class WipWarning(BaseModel):
    """One WIP warning a write earned. `person`: `user_id` / `name` are now over their limit;
    `review`: the team's review queue is now over its limit (count > limit). A warning never
    blocks: the change it describes is already saved."""

    kind: Literal["person", "review"]
    user_id: int | None = None
    name: str | None = None
    count: int
    limit: int


class TicketWriteResponse(TicketResponse):
    """The normal ticket response plus `wip_warnings` (D-06). Additive: old clients ignore it.
    Only `PATCH /tickets/{ref}` and `POST /tickets/{ref}/take` answer with it; an empty list
    when the write put nobody over."""

    wip_warnings: list[WipWarning] = Field(default_factory=list)


def wip_warnings_out(views: Iterable[WipWarningView]) -> list[WipWarning]:
    return [
        WipWarning(kind=w.kind, user_id=w.user_id, name=w.name, count=w.count, limit=w.limit)
        for w in views
    ]


# ── The lead's runtime settings: GET / PATCH /team/settings (D-01a..D-01c) ──


class TeamSettingsWip(BaseModel):
    person_limit: int
    blocked_extra: int
    review_limit: int


class TeamSettingsOverridden(BaseModel):
    """True where the lead stored a team value; False where the env default applies."""

    person_limit: bool
    blocked_extra: bool
    review_limit: bool


class UserRef(BaseModel):
    id: int
    name: str


class TeamSettingsOverrideOut(BaseModel):
    """A person's own WIP limit (D-01c); active non-system users only."""

    user_id: int
    name: str
    person_limit: int
    updated_at: datetime
    updated_by: UserRef | None


class TeamSettingsChangeOut(BaseModel):
    """One history row (D-01b). `field` is `wip_person_limit`, `wip_blocked_extra`,
    `wip_review_limit` or `override:<user_id>`; a null value is the env default, or no override."""

    id: int
    field: str
    old_value: int | None
    new_value: int | None
    changed_by: UserRef
    changed_at: datetime
    subject_user: UserRef | None  # the person of an `override:<user_id>` row


class TeamSettingsResponse(BaseModel):
    wip: TeamSettingsWip  # effective values
    defaults: TeamSettingsWip  # the env defaults
    overridden: TeamSettingsOverridden
    overrides: list[TeamSettingsOverrideOut]
    revision: int
    updated_at: datetime | None
    updated_by: UserRef | None
    history: list[TeamSettingsChangeOut]  # newest first, at most 20


def _nullable_int(lo: int, hi: int) -> dict:
    return {"anyOf": [{"type": "integer", "minimum": lo, "maximum": hi}, {"type": "null"}]}


_WIP_PATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "person_limit": _nullable_int(*PERSON_LIMIT_RANGE),
        "blocked_extra": _nullable_int(*BLOCKED_EXTRA_RANGE),
        "review_limit": _nullable_int(*REVIEW_LIMIT_RANGE),
    },
    "additionalProperties": False,
}
# The bounds the service enforces, published only (the fields stay `Any`, so validation and
# its order are unchanged): at most `MAX_OVERRIDES` entries, a `user_id` of at least 1.
_OVERRIDES_PATCH_SCHEMA = {
    "type": "array",
    "maxItems": MAX_OVERRIDES,
    "items": {
        "type": "object",
        "properties": {
            "user_id": {"type": "integer", "minimum": 1},
            "person_limit": _nullable_int(*PERSON_LIMIT_RANGE),
        },
        "required": ["user_id", "person_limit"],
        "additionalProperties": False,
    },
}


# The key a non-object PATCH body is wrapped under; never a real field, so the service refuses it.
NOT_AN_OBJECT_KEY = "<not an object>"


def _closed_object(schema: dict[str, Any]) -> None:
    """The model keeps unknown keys (`extra="allow"`) only so the service can refuse them after
    the role check; the published contract is a closed object."""
    schema["additionalProperties"] = False


class TeamSettingsPatch(BaseModel):
    """Send the `revision` you loaded. In `wip`, a field set to null goes back to the env
    default and an absent one stays as it is; in `overrides`, `person_limit` null removes that
    person's override. Any other top-level key is 422 `invalid_input` (a typo never saves
    nothing silently). Loose like `PhaseNumInput`: for any body that parses as JSON a member
    gets 403 before any 422 (an empty body or malformed JSON is 422 from the framework first),
    and `team_settings_service` checks `type(v) is int` (so `true`, `1.0` and `"2"` are
    refused) and refuses the unknown keys this model lets through."""

    model_config = ConfigDict(extra="allow", json_schema_extra=_closed_object)

    @model_validator(mode="before")
    @classmethod
    def _any_json_body(cls, data: Any) -> Any:
        """A JSON body that is not an object (`[1]`, `"x"`, `null`) becomes one unknown key, so
        it reaches the service and a member still gets 403 before the lead's 422 (D-18). An
        empty body or malformed JSON never gets here: FastAPI answers 422 first."""
        return data if isinstance(data, dict) else {NOT_AN_OBJECT_KEY: True}

    revision: Annotated[Any, WithJsonSchema({"type": "integer"})] = None
    wip: Annotated[Any, WithJsonSchema(_WIP_PATCH_SCHEMA)] = None
    overrides: Annotated[Any, WithJsonSchema(_OVERRIDES_PATCH_SCHEMA)] = None


def _wip_values(values: WipValuesView) -> TeamSettingsWip:
    return TeamSettingsWip(
        person_limit=values.person_limit,
        blocked_extra=values.blocked_extra,
        review_limit=values.review_limit,
    )


def _user_ref(ref: UserRefView | None) -> UserRef | None:
    return UserRef(id=ref.id, name=ref.name) if ref is not None else None


def team_settings_response(view: SettingsView) -> TeamSettingsResponse:
    """`GET` / `PATCH /team/settings` from a `team_settings_service.SettingsView`."""
    return TeamSettingsResponse(
        wip=_wip_values(view.wip),
        defaults=_wip_values(view.defaults),
        overridden=TeamSettingsOverridden(
            person_limit=view.overridden.person_limit,
            blocked_extra=view.overridden.blocked_extra,
            review_limit=view.overridden.review_limit,
        ),
        overrides=[
            TeamSettingsOverrideOut(
                user_id=o.user_id,
                name=o.name,
                person_limit=o.person_limit,
                updated_at=o.updated_at,
                updated_by=_user_ref(o.updated_by),
            )
            for o in view.overrides
        ],
        revision=view.revision,
        updated_at=view.updated_at,
        updated_by=_user_ref(view.updated_by),
        history=[
            TeamSettingsChangeOut(
                id=c.id,
                field=c.field,
                old_value=c.old_value,
                new_value=c.new_value,
                changed_by=UserRef(id=c.changed_by.id, name=c.changed_by.name),
                changed_at=c.changed_at,
                subject_user=_user_ref(c.subject_user),
            )
            for c in view.history
        ],
    )
