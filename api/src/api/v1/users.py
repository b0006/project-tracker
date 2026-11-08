"""/api/v1/users — list, create, detail, patch, role, reset password, deactivate, reactivate.

Creating accounts is lead-only; the check lives in `user_service` (D-06). Members keep read access
to the list for assignee pickers (D-05).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.errors import NotFoundError
from ...models import User
from ...schemas import (
    RoleChangeRequest,
    TemporaryPasswordResponse,
    UserCreateRequest,
    UserPatchRequest,
    UserResponse,
)
from ...services import user_service

router = APIRouter()


@router.get("", response_model=list[UserResponse])
async def list_users(
    _: User = Depends(get_current_user),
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
    return [UserResponse.model_validate(u) for u in rows]


@router.post("", response_model=TemporaryPasswordResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TemporaryPasswordResponse:
    """Lead-only. The temporary password is in this response body and nowhere else (D-10)."""
    u, temp = await user_service.create_user(
        db,
        actor=current_user,
        username=data.username,
        name=data.name,
        role=data.role,
        github_login=data.github_login,
    )
    await db.commit()
    await db.refresh(u)
    return TemporaryPasswordResponse(user=UserResponse.model_validate(u), temporary_password=temp)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    u = await db.get(User, user_id)
    if not u or u.is_system:  # D-18: the GitHub account is not a user you can look up
        raise NotFoundError("not_found", "User not found.")
    return UserResponse.model_validate(u)


@router.patch("/{user_id}", response_model=UserResponse)
async def patch_user(
    user_id: int,
    data: UserPatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Self, or a lead for anyone. Profile fields only; no password writes here. The GitHub
    handle (`github_login`) is lead-only, even on your own account (D-19)."""
    u = await user_service.update_profile(
        db, actor=current_user, user_id=user_id, changes=data.model_dump(exclude_unset=True)
    )
    await db.commit()
    await db.refresh(u)
    return UserResponse.model_validate(u)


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
    return UserResponse.model_validate(u)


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
    return TemporaryPasswordResponse(user=UserResponse.model_validate(u), temporary_password=temp)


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
    return UserResponse.model_validate(u)
