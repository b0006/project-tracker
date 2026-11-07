from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

# Loose rule — any non-blank, no-whitespace identifier. Previously enforced an email shape
# (`foo@bar`); relaxed per product decision so usernames like "claude" or "qa" are fine too.
USERNAME_RE = r"^\S+$"


class UserResponse(BaseModel):
    id: int
    username: str
    name: str
    is_active: bool
    avatar_color: str | None = None
    role: str
    must_change_password: bool

    model_config = {"from_attributes": True}


class LoginRequest(BaseModel):
    username: str = Field(pattern=USERNAME_RE, min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("username", mode="before")
    @classmethod
    def _username(cls, v: object) -> object:
        # Trim before the pattern check, so " lead " signs in as "lead" and "   " is a 422 (D-19).
        return v.strip() if isinstance(v, str) else v


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class ChangePasswordRequest(BaseModel):
    # Lengths only. The password policy lives in user_service, so the client gets stable codes
    # (password_too_short, ...) instead of a 422.
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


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
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None

    model_config = {"from_attributes": True}


# Back-compat alias so other schema modules can keep importing the name.
EMAIL_RE = USERNAME_RE
