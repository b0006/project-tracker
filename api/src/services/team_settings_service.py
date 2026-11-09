"""The lead's runtime WIP limits (Phase 5.4, D-01, D-01a..D-01c).

The env (`WIP_PERSON_LIMIT`, `WIP_BLOCKED_EXTRA`, `WIP_REVIEW_LIMIT`) gives the defaults; a lead
can store a team value for each (NULL = back to the env default) and a personal per-person limit
for some teammates. Every effective change is attributed and kept in the append-only
`team_settings_changes` history, and `wip_service` reads the stored values, so the board's
numbers follow at once.

Reads are for any active user. The one write, `update_settings`, is lead-only: `require_lead`
is its first statement, before the revision or any value is looked at (D-18), so a member
learns only "forbidden". The request body is loose (`schemas/wip.TeamSettingsPatch`) and every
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


def _check_revision(revision: object, current: int) -> None:
    if revision is None:
        raise UnprocessableError("revision_required", "Send the revision you loaded.")
    if revision != current:
        raise ConflictError(
            "stale_settings",
            "Someone changed the limits. Reload to see the latest.",
            extra={"revision": current},
        )


async def update_settings(db: AsyncSession, *, actor: User, patch: dict) -> SettingsView:
    """A lead changes the team limits with the `revision` they loaded. A value set to null goes
    back to the env default. A patch that changes nothing writes nothing and keeps the revision;
    an effective one writes one history row per changed field and bumps the revision once.
    Only flushes."""
    require_lead(actor)
    row = await _row(db)
    current = row.revision if row is not None else 1
    _check_revision(patch.get("revision"), current)
    wip = patch.get("wip") or {}

    team_changes: list[tuple[str, int | None, int | None]] = []
    for key, (column, _) in _WIP_FIELDS.items():
        if key not in wip:
            continue
        old = getattr(row, column) if row is not None else None
        new = wip[key]
        if new != old:
            team_changes.append((column, old, new))

    if not team_changes:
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
    row.revision = current + 1
    row.updated_at = now
    row.updated_by = actor.id
    await db.flush()
    return await get_settings(db)
