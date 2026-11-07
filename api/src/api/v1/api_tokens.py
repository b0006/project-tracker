"""/api/v1/auth/api-tokens — issue/list/revoke per-user API tokens."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.db import get_db
from ...core.deps import get_current_user
from ...core.security import generate_api_token
from ...models import ApiToken, User
from ...schemas import ApiTokenCreateRequest, ApiTokenCreateResponse, ApiTokenListItem

router = APIRouter()


@router.post("", response_model=ApiTokenCreateResponse, status_code=status.HTTP_201_CREATED)
async def issue_api_token(
    data: ApiTokenCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiTokenCreateResponse:
    raw, hashed = generate_api_token()
    rec = ApiToken(user_id=current_user.id, name=data.name, token_hash=hashed)
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return ApiTokenCreateResponse(
        id=rec.id,
        name=rec.name,
        token=raw,
        created_at=rec.created_at,
    )


@router.get("", response_model=list[ApiTokenListItem])
async def list_api_tokens(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApiTokenListItem]:
    rows = (
        (
            await db.execute(
                select(ApiToken)
                .where(ApiToken.user_id == current_user.id)
                .order_by(ApiToken.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [ApiTokenListItem.model_validate(r) for r in rows]


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_token(
    token_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    rec = await db.get(ApiToken, token_id)
    if not rec or rec.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Token not found")
    if rec.revoked_at is None:
        rec.revoked_at = datetime.now(UTC)
        await db.commit()
