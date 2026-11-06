from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# Loose rule — any non-blank, no-whitespace identifier. Previously enforced an email shape
# (`foo@bar`); relaxed per product decision so usernames like "claude" or "qa" are fine too.
USERNAME_RE = r"^\S+$"


class UserResponse(BaseModel):
    id: int
    username: str
    name: str
    is_active: bool
    avatar_color: Optional[str] = None

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    username: str = Field(pattern=USERNAME_RE, min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class ApiTokenCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class ApiTokenCreateResponse(BaseModel):
    id: int
    name: str
    token: str  # raw token, shown ONCE at issue time
    created_at: datetime


class ApiTokenListItem(BaseModel):
    id: int
    name: str
    created_at: datetime
    last_used_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# Back-compat alias so other schema modules can keep importing the name.
EMAIL_RE = USERNAME_RE
