from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

# Loose rule — any non-blank, no-whitespace identifier. Previously enforced an email shape
# (`foo@bar`); relaxed per product decision so usernames like "claude" or "qa" are fine too.
USERNAME_RE = r"^\S+$"

# The validation context that shows `email` and `email_verified` (D-04): only for the user
# themselves (`self_view`) and for leads (`api/v1/users.py` `user_out`). Without it both are None,
# so a call site that forgets the viewer leaks nothing (T-05.1-12).
SHOW_CONTACT: dict[str, bool] = {"show_contact": True}

# ORM attributes never copied as-is: the bound GitHub id is never exposed (T-04-19), the email
# only with SHOW_CONTACT, and the verification time only as the `email_verified` flag.
_NOT_COPIED = frozenset({"email", "email_verified"})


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
    # Contact details (Phase 5.1). `email` and `email_verified` are set only for the user
    # themselves and for leads (D-04), None for everyone else. `telegram_handle` (stored without
    # the `@`) and `self_registered_at` (when the user registered themselves; None for accounts a
    # lead created) are visible to every member.
    email: str | None = None
    email_verified: bool | None = None
    telegram_handle: str | None = None
    self_registered_at: datetime | None = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _derived(cls, data: Any, info: ValidationInfo) -> Any:
        """From an ORM user: derive `github_linked` from the bound id and drop the id itself, and
        fill `email` / `email_verified` only under the SHOW_CONTACT context (D-04). A dict (built
        by our own code from an already-shown response) passes through."""
        if isinstance(data, dict):
            if "github_user_id" not in data:
                return data
            out = {k: v for k, v in data.items() if k != "github_user_id"}
            return {**out, "github_linked": data["github_user_id"] is not None}
        fields = {
            name: getattr(data, name)
            for name in cls.model_fields
            if name not in _NOT_COPIED and hasattr(data, name)
        }
        fields["github_linked"] = getattr(data, "github_user_id", None) is not None
        if info.context and info.context.get("show_contact"):
            fields["email"] = getattr(data, "email", None)
            fields["email_verified"] = getattr(data, "email_verified_at", None) is not None
        return fields


def self_view(user: Any) -> UserResponse:
    """The caller's own `UserResponse`, with their email (D-04): `/auth/me` and every
    `LoginResponse`."""
    return UserResponse.model_validate(user, context=SHOW_CONTACT)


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
    # Optional only inside the fresh link window (D-10): within 15 minutes of an email-link sign-in
    # the server skips it. Anywhere else a missing one is 400 `invalid_current_password`.
    current_password: str | None = Field(default=None, min_length=1, max_length=200)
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
