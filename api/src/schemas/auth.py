from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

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
    # The member's GitHub handle (lead-set) and whether its numeric id is bound yet (D-19): My
    # work tells a member without a handle why "Reviews requested" is empty. The numeric id
    # itself is never exposed (T-04-19).
    github_login: str | None = None
    github_linked: bool = False

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _github_linked(cls, data: Any) -> Any:
        """Derive `github_linked` from the bound id and drop the id itself."""
        if isinstance(data, dict):
            if "github_user_id" not in data:
                return data
            out = {k: v for k, v in data.items() if k != "github_user_id"}
            return {**out, "github_linked": data["github_user_id"] is not None}
        fields = {name: getattr(data, name) for name in cls.model_fields if hasattr(data, name)}
        return {**fields, "github_linked": getattr(data, "github_user_id", None) is not None}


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
