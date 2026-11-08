"""/api/v1/users — list, create, detail, patch, role, reset password, sign-in link, deactivate,
reactivate.

Creating accounts is lead-only; the check lives in `user_service` (D-06). Members keep read access
to the list for assignee pickers (D-05). Every user in a response goes through `user_out`, so a
teammate's email is shown only to that teammate and to leads (D-04).
"""

from __future__ import annotations

import logging
import traceback
from contextlib import AbstractAsyncContextManager
from datetime import datetime

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import get_current_user, get_link_auth_time, link_window_open, utcnow
from ...core.errors import NotFoundError
from ...integrations.github_client import GitHubClient
from ...models import User
from ...schemas import (
    InviteResult,
    LoginLinkResponse,
    RoleChangeRequest,
    TemporaryPasswordResponse,
    UserCreateRequest,
    UserPatchRequest,
    UserPatchResponse,
    UserResponse,
)
from ...schemas.auth import SHOW_CONTACT
from ...services import authz, signin_service, user_service
from ...worker import runners
from .auth import limiter

router = APIRouter()
log = logging.getLogger(__name__)


def user_out(u: User, viewer: User) -> UserResponse:
    """`u` as `viewer` may see it (D-04): with `email` and `email_verified` when the viewer is
    that user or a lead, else with both None."""
    if viewer.id == u.id or authz.is_lead(viewer):
        return UserResponse.model_validate(u, context=SHOW_CONTACT)
    return UserResponse.model_validate(u)


def github_client() -> AbstractAsyncContextManager[GitHubClient | None]:
    """The server's GitHub client, or None without `GITHUB_TOKEN` (D-24). Tests replace this
    with a client on `httpx.MockTransport`."""
    return GitHubClient.maybe(settings)


async def _invite(db: AsyncSession, login: str | None) -> InviteResult:
    """The org invite of D-20, after the handle is committed. Ends the session's read
    transaction first (the refresh opened one, and every transaction holds the SQLite write
    lock), so nothing is open while GitHub answers (T-04-42).

    Total (WR-06 surface): the account or handle is already committed, and on create the
    one-time temporary password is only in this response, so no exception from the optional
    invite (an httpx error the client does not map, a bug in the runner) may turn the request
    into a 500. Anything unexpected is `failed` / `other`; the log carries the exception class
    and its stack (`_sanitized_trace`), never a message that could carry a request detail."""
    await db.commit()
    try:
        async with github_client() as client:
            if client is None or login is None:
                outcome = runners.NO_TOKEN
            else:
                outcome = await runners.invite_to_org(client, org=settings.GITHUB_ORG, login=login)
    except Exception as exc:  # never lose the temporary password over the optional invite
        log.error("org invite failed unexpectedly: %s", _sanitized_trace(exc))
        return InviteResult(status="failed", reason="other")
    return InviteResult(status=outcome.status, reason=outcome.reason)


def _sanitized_trace(exc: BaseException) -> str:
    """The class and the stack frames (file, line, function, source line) of `exc` and of the
    exceptions it was raised from, without any exception message (IN-05 R2): enough to find a
    runner bug from the logs, while a message that may quote a GitHub response body, a header
    or a URL never reaches them. `logging.exception` would print `str(exc)`; this does not."""
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen and len(parts) < 4:
        seen.add(id(current))
        frames = "".join(traceback.format_list(traceback.extract_tb(current.__traceback__)))
        parts.append(f"{type(current).__name__} (message withheld)\n{frames.rstrip()}")
        current = current.__cause__ or current.__context__
    return "\n-- raised while handling --\n".join(parts)


@router.get("", response_model=list[UserResponse])
async def list_users(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
    rows = (
        (
            await db.execute(
                # The built-in GitHub account is never a teammate (D-18): not in the users table,
                # the assignee pickers or mention autocomplete.
                select(User)
                .where(User.is_system.is_(False))
                .order_by(User.is_active.desc(), User.name.asc(), User.id.asc())
            )
        )
        .scalars()
        .all()
    )
    return [user_out(u, current_user) for u in rows]


@router.post("", response_model=TemporaryPasswordResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TemporaryPasswordResponse:
    """Lead-only. The temporary password is in this response body and nowhere else (D-10).
    With `send_invite` the GitHub handle is invited to the org after the account is committed,
    and `invite` says how that went; the account and handle exist either way (D-20)."""
    u, temp = await user_service.create_user(
        db,
        actor=current_user,
        username=data.username,
        name=data.name,
        role=data.role,
        github_login=data.github_login,
        send_invite=data.send_invite,
        email=data.email,
        telegram_handle=data.telegram_handle,
    )
    await db.commit()
    await db.refresh(u)
    user = user_out(u, current_user)
    invite = await _invite(db, u.github_login) if data.send_invite else None
    return TemporaryPasswordResponse(user=user, temporary_password=temp, invite=invite)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    u = await db.get(User, user_id)
    if not u or u.is_system:  # D-18: the GitHub account is not a user you can look up
        raise NotFoundError("not_found", "User not found.")
    return user_out(u, current_user)


@router.patch("/{user_id}", response_model=UserPatchResponse)
@limiter.limit(lambda: settings.PROFILE_PATCH_RATE_LIMIT)
async def patch_user(
    request: Request,
    user_id: int,
    data: UserPatchRequest,
    current_user: User = Depends(get_current_user),
    auth_time: datetime | None = Depends(get_link_auth_time),
    db: AsyncSession = Depends(get_db),
) -> UserPatchResponse:
    """Self, or a lead for anyone. Profile fields only; no password writes here. The GitHub
    handle (`github_login`) and `send_invite` are lead-only, even on your own account (D-19).
    With `send_invite` the saved handle is invited to the org after the commit, outside any
    transaction, and `invite` says how that went; the handle stays saved either way (D-20).

    `email` and `telegram_handle` are self-or-lead fields. Changing your own email needs
    `current_password` (D-03, 400 `invalid_current_password`) unless you signed in by an email
    link less than 15 minutes ago (the fresh link window, D-10); the address is stored unverified
    and your unused sign-in and verify links are cancelled (A3). A confirmation mail goes to the
    new address, at most 3 an hour together with resends: above that the change is 429
    `rate_limited` and nothing is saved."""
    changes = data.model_dump(exclude_unset=True)
    proof = None
    if "email" in changes and user_id == current_user.id:
        # WR-32: end the auth lookup's transaction (and the BEGIN IMMEDIATE write lock) before
        # Argon2. commit, not rollback: expire_on_commit=False keeps `current_user` loaded.
        await db.commit()
        proof = await user_service.check_email_change_proof(
            actor=current_user,
            user_id=user_id,
            changes=changes,
            link_window_open=link_window_open(auth_time, utcnow()),
        )
    u = await user_service.update_profile(
        db, actor=current_user, user_id=user_id, changes=changes, email_proof=proof
    )
    await db.commit()
    await db.refresh(u)
    user = user_out(u, current_user)
    invite = await _invite(db, u.github_login) if data.send_invite else None
    return UserPatchResponse(**user.model_dump(), invite=invite)


@router.patch("/{user_id}/role", response_model=UserResponse)
async def set_user_role(
    user_id: int,
    data: RoleChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Lead-only (D-05). Never demotes the last active lead (409 `last_lead`). Sessions stay
    valid: roles are read from the DB on every request (D-16)."""
    u = await user_service.set_role(db, actor=current_user, user_id=user_id, role=data.role)
    await db.commit()
    await db.refresh(u)
    return user_out(u, current_user)


@router.post("/{user_id}/reset-password", response_model=TemporaryPasswordResponse)
async def reset_password(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TemporaryPasswordResponse:
    """Lead-only (D-11). No request body: the lead never supplies a password. The new temporary
    password is in this response and nowhere else; the user's sessions and API tokens die."""
    u, temp = await user_service.reset_password(db, actor=current_user, user_id=user_id)
    await db.commit()
    await db.refresh(u)
    return TemporaryPasswordResponse(user=user_out(u, current_user), temporary_password=temp)


@router.post("/{user_id}/login-link", response_model=LoginLinkResponse)
async def create_login_link(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LoginLinkResponse:
    """Lead-only (D-11): a one-time sign-in link for a teammate, valid 24 hours, superseding
    their older unused ones. No request body. The URL is in this response and nowhere else (not
    in a log, not over MCP); it works whether or not the teammate has an email."""
    url, expires_at = await signin_service.create_lead_login_link(
        db, actor=current_user, user_id=user_id, now=utcnow()
    )
    await db.commit()
    return LoginLinkResponse(url=url, expires_at=expires_at)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Lead-only; never yourself, never the last active lead (D-03). History is kept."""
    await user_service.deactivate_user(db, actor=current_user, user_id=user_id)
    await db.commit()


@router.post("/{user_id}/reactivate", response_model=UserResponse)
async def reactivate_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Lead-only. The user's password and API tokens work again."""
    u = await user_service.reactivate_user(db, actor=current_user, user_id=user_id)
    await db.commit()
    await db.refresh(u)
    return user_out(u, current_user)
