"""The lead's runtime WIP limits (Phase 5.4, D-01, D-01a..D-01c).

The env (`WIP_PERSON_LIMIT`, `WIP_BLOCKED_EXTRA`, `WIP_REVIEW_LIMIT`) gives the defaults; a lead
can store a team value for each (NULL = back to the env default) and a personal per-person limit
for some teammates. Every effective change is attributed and kept in the append-only
`team_settings_changes` history, and `wip_service` reads the stored values, so the board's
numbers follow at once.

Reads are for any active user. The one write, `update_settings`, is lead-only: `require_lead`
is its first statement, before the revision or any value is looked at (D-18), so a member
learns only "forbidden" (for any body that parses as JSON: an empty body or malformed JSON is
422 from FastAPI before this runs). The request body is loose (`schemas/wip.TeamSettingsPatch`) and every
value is checked here with `type(v) is int`, so `true`, `1.0` and `"2"` are refused.

Services flush, the adapter commits. Settings changes are not ticket events: no `log_event`,
no activity row and no notification. Only REST writes here (no MCP tool, no CLI command), so
the actor is always a `User`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.errors import ConflictError, UnprocessableError
from ..core.wip import BLOCKED_EXTRA_RANGE, PERSON_LIMIT_RANGE, REVIEW_LIMIT_RANGE
from ..models import TeamSettings, TeamSettingsChange, TeamSettingsOverride, User
from .authz import require_lead

HISTORY_LIMIT = 20
SETTINGS_ID = 1
OVERRIDE_FIELD_PREFIX = "override:"
_OVERRIDE_KEYS = {"user_id", "person_limit"}
_PATCH_KEYS = {"revision", "wip", "overrides"}
# At most this many overrides per PATCH: the team is nine people, so a longer list is a client
# bug, and an unbounded one could pass SQLite's bound-parameter limit (a 500, not a 422).
MAX_OVERRIDES = 50
# The largest SQLite INTEGER: a bigger `user_id` would make aiosqlite raise OverflowError on
# bind (a 500), so it is refused as `invalid_wip_override` before any query.
_MAX_USER_ID = 2**63 - 1

# The PATCH `wip` key → (the column, its inclusive range). The column name is also the
# history row's `field`.
_WIP_FIELDS: dict[str, tuple[str, tuple[int, int]]] = {
    "person_limit": ("wip_person_limit", PERSON_LIMIT_RANGE),
    "blocked_extra": ("wip_blocked_extra", BLOCKED_EXTRA_RANGE),
    "review_limit": ("wip_review_limit", REVIEW_LIMIT_RANGE),
}


@dataclass(frozen=True)
class UserRefView:
    id: int
    name: str


@dataclass(frozen=True)
class WipValuesView:
    person_limit: int
    blocked_extra: int
    review_limit: int


@dataclass(frozen=True)
class OverriddenView:
    person_limit: bool
    blocked_extra: bool
    review_limit: bool


@dataclass(frozen=True)
class OverrideView:
    user_id: int
    name: str
    person_limit: int
    updated_at: datetime
    updated_by: UserRefView | None


@dataclass(frozen=True)
class ChangeView:
    id: int
    field: str
    old_value: int | None
    new_value: int | None
    changed_by: UserRefView
    changed_at: datetime
    subject_user: UserRefView | None  # the person of an `override:<id>` row


@dataclass(frozen=True)
class SettingsView:
    wip: WipValuesView  # the effective values
    defaults: WipValuesView  # the env defaults
    overridden: OverriddenView  # True where a team value is stored
    overrides: list[OverrideView]  # active non-system users only, roster order
    revision: int
    updated_at: datetime | None
    updated_by: UserRefView | None
    history: list[ChangeView]  # newest first, at most HISTORY_LIMIT


def env_defaults() -> WipValuesView:
    return WipValuesView(
        person_limit=settings.WIP_PERSON_LIMIT,
        blocked_extra=settings.WIP_BLOCKED_EXTRA,
        review_limit=settings.WIP_REVIEW_LIMIT,
    )


async def _row(db: AsyncSession) -> TeamSettings | None:
    """The one row; None on a `create_all` DB, which reads as all NULL with revision 1."""
    return await db.get(TeamSettings, SETTINGS_ID)


def _subject_id(field: str) -> int | None:
    if field.startswith(OVERRIDE_FIELD_PREFIX):
        return int(field.removeprefix(OVERRIDE_FIELD_PREFIX))
    return None


def _subject_ref(field: str, names: dict[int, UserRefView]) -> UserRefView | None:
    subject = _subject_id(field)
    return names.get(subject) if subject is not None else None


async def _names(db: AsyncSession, ids: set[int]) -> dict[int, UserRefView]:
    if not ids:
        return {}
    rows = (await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).all()
    return {uid: UserRefView(id=uid, name=name) for uid, name in rows}


async def get_settings(db: AsyncSession) -> SettingsView:
    """The effective limits, the env defaults, which ones the lead set, the active overrides and
    the last `HISTORY_LIMIT` changes, newest first. Read-only."""
    row = await _row(db)
    defaults = env_defaults()
    stored = {
        key: (getattr(row, column) if row is not None else None)
        for key, (column, _) in _WIP_FIELDS.items()
    }
    wip = WipValuesView(
        **{
            key: (value if value is not None else getattr(defaults, key))
            for key, value in stored.items()
        }
    )
    overridden = OverriddenView(**{key: value is not None for key, value in stored.items()})

    override_rows = (
        await db.execute(
            select(TeamSettingsOverride, User)
            .join(User, User.id == TeamSettingsOverride.user_id)
            .where(User.is_active.is_(True), User.is_system.is_(False))
        )
    ).all()
    override_rows = sorted(
        override_rows, key=lambda r: (r[1].name.casefold(), r[1].username.casefold())
    )
    changes = (
        (
            await db.execute(
                select(TeamSettingsChange)
                .order_by(TeamSettingsChange.id.desc())
                .limit(HISTORY_LIMIT)
            )
        )
        .scalars()
        .all()
    )

    ids: set[int] = set()
    if row is not None and row.updated_by is not None:
        ids.add(row.updated_by)
    for override, _ in override_rows:
        if override.updated_by is not None:
            ids.add(override.updated_by)
    for change in changes:
        ids.add(change.changed_by)
        subject = _subject_id(change.field)
        if subject is not None:
            ids.add(subject)
    names = await _names(db, ids)

    return SettingsView(
        wip=wip,
        defaults=defaults,
        overridden=overridden,
        overrides=[
            OverrideView(
                user_id=user.id,
                name=user.name,
                person_limit=override.wip_person_limit,
                updated_at=override.updated_at,
                updated_by=names.get(override.updated_by) if override.updated_by else None,
            )
            for override, user in override_rows
        ],
        revision=row.revision if row is not None else 1,
        updated_at=row.updated_at if row is not None else None,
        updated_by=names.get(row.updated_by) if row is not None and row.updated_by else None,
        history=[
            ChangeView(
                id=change.id,
                field=change.field,
                old_value=change.old_value,
                new_value=change.new_value,
                changed_by=names.get(change.changed_by)
                or UserRefView(id=change.changed_by, name=""),
                changed_at=change.changed_at,
                subject_user=_subject_ref(change.field, names),
            )
            for change in changes
        ],
    )


def _strict_int(value: object) -> bool:
    """A JSON whole number: `true` (a bool, which subclasses int), `1.0` and `"2"` are not."""
    return type(value) is int


def _valid_user_id(value: object) -> bool:
    """A strict int that can be a user id: positive and inside SQLite's INTEGER range."""
    return type(value) is int and 1 <= value <= _MAX_USER_ID


def _check_revision(revision: object, current: int) -> None:
    if revision is None:
        raise UnprocessableError("revision_required", "Send the revision you loaded.")
    if not _strict_int(revision):
        raise UnprocessableError("invalid_input", "revision is a whole number.")
    if revision != current:
        raise ConflictError(
            "stale_settings",
            "Someone changed the limits. Reload to see the latest.",
            extra={"revision": current},
        )


def _check_keys(patch: dict) -> None:
    """Only `revision`, `wip` and `overrides` at the top level: a typo (`wipp`, `override`) would
    otherwise answer 200 with nothing saved. Runs after `require_lead` (D-18)."""
    if not set(patch) <= _PATCH_KEYS:
        raise UnprocessableError(
            "invalid_input", "Send a JSON object with only revision, wip and overrides."
        )


def _shape(patch: dict) -> tuple[dict, list[dict]]:
    """`wip` an object with only the three known keys, `overrides` a list of
    `{user_id, person_limit}` objects; absent or null is "nothing to change"."""
    wip = patch.get("wip")
    if wip is None:
        wip = {}
    if not isinstance(wip, dict) or not set(wip) <= set(_WIP_FIELDS):
        raise UnprocessableError(
            "invalid_input",
            "wip is an object with person_limit, blocked_extra and review_limit only.",
        )
    overrides = patch.get("overrides")
    if overrides is None:
        overrides = []
    if not isinstance(overrides, list) or not all(
        isinstance(item, dict) and set(item) == _OVERRIDE_KEYS for item in overrides
    ):
        raise UnprocessableError(
            "invalid_input", "overrides is a list of {user_id, person_limit} objects."
        )
    if len(overrides) > MAX_OVERRIDES:
        raise UnprocessableError(
            "invalid_input", f"Send at most {MAX_OVERRIDES} overrides in one change."
        )
    return wip, overrides


def _check_limit(field: str, value: object, lo: int, hi: int) -> None:
    if value is None or (_strict_int(value) and lo <= value <= hi):
        return
    raise UnprocessableError(
        "invalid_wip_limit",
        f"{field} is a whole number from {lo} to {hi}.",
        extra={"field": field, "min": lo, "max": hi},
    )


def _refuse_override(user_id: object) -> None:
    """Echo `user_id` only when it is a valid id: anything else (a string, an object, a huge
    number, or `NaN`, which the JSON renderer refuses) comes back as null, never copied."""
    if _valid_user_id(user_id):
        raise UnprocessableError(
            "invalid_wip_override",
            f"User {user_id} can't get a personal WIP limit.",
            extra={"user_id": user_id},
        )
    raise UnprocessableError(
        "invalid_wip_override",
        "user_id is a whole number naming a teammate.",
        extra={"user_id": None},
    )


async def _check_overrides(db: AsyncSession, overrides: list[dict]) -> None:
    """Each `user_id` a strict int from 1 to SQLite's INTEGER maximum, once per PATCH, naming an existing non-system user who is
    active when a limit is set (any existing non-system user when it is cleared, so a cleanup is
    never refused, RESEARCH A5); each `person_limit` null or a strict int in the per-person
    range (D-01c)."""
    ids = {item["user_id"] for item in overrides if _valid_user_id(item["user_id"])}
    users: dict[int, User] = {}
    if ids:
        rows = (await db.execute(select(User).where(User.id.in_(ids)))).scalars().all()
        users = {u.id: u for u in rows}
    lo, hi = PERSON_LIMIT_RANGE
    seen: set[int] = set()
    for item in overrides:
        user_id, limit = item["user_id"], item["person_limit"]
        if not _valid_user_id(user_id) or user_id in seen:
            _refuse_override(user_id)
        seen.add(user_id)
        user = users.get(user_id)
        if user is None or user.is_system or (limit is not None and not user.is_active):
            _refuse_override(user_id)
        if limit is not None and not (_strict_int(limit) and lo <= limit <= hi):
            raise UnprocessableError(
                "invalid_wip_limit",
                f"The personal limit of user {user_id} is a whole number from {lo} to {hi}.",
                extra={"field": "override", "user_id": user_id, "min": lo, "max": hi},
            )


async def update_settings(db: AsyncSession, *, actor: User, patch: dict) -> SettingsView:
    """A lead changes the WIP limits with the `revision` they loaded (D-01a..D-01c). In `wip` a
    value set to null goes back to the env default; in `overrides` a null `person_limit`
    removes that person's limit. The order (RESEARCH Q7): role, top-level keys, revision,
    shapes, values, then the diff. A patch that changes nothing writes nothing and keeps the
    revision; an effective one writes one history row per changed field and bumps the revision
    once. Only flushes."""
    require_lead(actor)
    _check_keys(patch)
    row = await _row(db)
    current = row.revision if row is not None else 1
    _check_revision(patch.get("revision"), current)
    wip, overrides = _shape(patch)
    for key, value in wip.items():
        _check_limit(key, value, *_WIP_FIELDS[key][1])
    await _check_overrides(db, overrides)

    team_changes: list[tuple[str, int | None, int | None]] = []
    for key, (column, _) in _WIP_FIELDS.items():
        if key not in wip:
            continue
        old = getattr(row, column) if row is not None else None
        if wip[key] != old:
            team_changes.append((column, old, wip[key]))

    stored: dict[int, TeamSettingsOverride] = {}
    if overrides:
        ids = [item["user_id"] for item in overrides]
        stored = {
            o.user_id: o
            for o in (
                await db.execute(
                    select(TeamSettingsOverride).where(TeamSettingsOverride.user_id.in_(ids))
                )
            )
            .scalars()
            .all()
        }
    override_changes: list[tuple[int, int | None, int | None]] = []
    for item in overrides:
        existing = stored.get(item["user_id"])
        old = existing.wip_person_limit if existing is not None else None
        if item["person_limit"] != old:
            override_changes.append((item["user_id"], old, item["person_limit"]))

    if not team_changes and not override_changes:
        return await get_settings(db)

    now = datetime.now(UTC)
    if row is None:
        row = TeamSettings(id=SETTINGS_ID, revision=1)
        db.add(row)
    for column, old, new in team_changes:
        setattr(row, column, new)
        db.add(
            TeamSettingsChange(
                field=column, old_value=old, new_value=new, changed_by=actor.id, changed_at=now
            )
        )
    for user_id, old, new in override_changes:
        existing = stored.get(user_id)
        if new is None:
            assert existing is not None  # old != new, so a row exists
            await db.delete(existing)
        elif existing is None:
            db.add(
                TeamSettingsOverride(
                    user_id=user_id, wip_person_limit=new, updated_at=now, updated_by=actor.id
                )
            )
        else:
            existing.wip_person_limit = new
            existing.updated_at = now
            existing.updated_by = actor.id
        db.add(
            TeamSettingsChange(
                field=f"{OVERRIDE_FIELD_PREFIX}{user_id}",
                old_value=old,
                new_value=new,
                changed_by=actor.id,
                changed_at=now,
            )
        )
    row.revision = current + 1
    row.updated_at = now
    row.updated_by = actor.id
    await db.flush()
    return await get_settings(db)
