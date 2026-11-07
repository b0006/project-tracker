"""/api/v1/users — list, create, detail, patch, deactivate. All users are admin."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.security import hash_password
from ...models import User
from ...schemas import UserCreateRequest, UserPatchRequest, UserResponse

router = APIRouter()


@router.get("", response_model=list[UserResponse])
async def list_users(
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
    rows = (
        (await db.execute(select(User).order_by(User.is_active.desc(), User.name.asc())))
        .scalars()
        .all()
    )
    return [UserResponse.model_validate(u) for u in rows]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    data: UserCreateRequest,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    existing = await db.execute(select(User).where(User.username == data.username))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Username already in use")
    u = User(
        username=data.username,
        name=data.name,
        password_hash=hash_password(data.password),
        is_active=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return UserResponse.model_validate(u)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    u = await db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    return UserResponse.model_validate(u)


@router.patch("/{user_id}", response_model=UserResponse)
async def patch_user(
    user_id: int,
    data: UserPatchRequest,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    u = await db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    patch = data.model_dump(exclude_unset=True)

    # Username change must stay unique
    if "username" in patch and patch["username"] != u.username:
        existing = await db.execute(select(User).where(User.username == patch["username"]))
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail="Username already in use")

    if "password" in patch:
        u.password_hash = hash_password(patch.pop("password"))
    for k, v in patch.items():
        setattr(u, k, v)
    await db.commit()
    await db.refresh(u)
    return UserResponse.model_validate(u)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    u = await db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if u.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    u.is_active = False
    await db.commit()
