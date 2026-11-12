from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from ..core import timezones
from .meeting import MeetingPrefs, prefs_out

# Loose rule — any non-blank, no-whitespace identifier. Previously enforced an email shape
# (`foo@bar`); relaxed per product decision so usernames like "claude" or "qa" are fine too.
USERNAME_RE = r"^\S+$"

# The validation context that shows `email` and `email_verified` (D-04): only for the user
# themselves (`self_view`) and for leads (`api/v1/users.py` `user_out`). Without it both are None,
# so a call site that forgets the viewer leaks nothing (T-05.1-12).
SHOW_CONTACT: dict[str, bool] = {"show_contact": True}

# ORM attributes never copied as-is: the bound GitHub id and the Telegram chat id are never
# exposed (T-04-19, Phase 6 D-25; neither is a model field), the email only with SHOW_CONTACT,
# and the verification time only as the `email_verified` flag. The nullable `timezone` column is
# never copied raw either: every read carries the effective zone (`core.timezones.effective`).
_NOT_COPIED = frozenset(
    {"email", "email_verified", "timezone", "timezone_is_default", "meeting_prefs"}
)

# Raw ids a dict may carry, each dropped and turned into its `*_linked` flag.
_LINKED_FROM = {"github_user_id": "github_linked", "telegram_chat_id": "telegram_linked"}


class UserResponse(BaseModel):
    id: int
    username: str
    name: str
    is_active: bool
    avatar_color: str | None = None
    role: str
    # The raw lead-set flag (Phase 8, D-10): a member with it is a sub-lead and may assign and
    # unassign other people. Team-visible like `role`. A lead may assign anyone with or without it.
    can_assign: bool = False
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
    # Whether the tracker's bot can message this user (Phase 6, D-24 gate amendment): the user
    # connected Telegram in Settings. A boolean for everyone; the chat id is never exposed (D-25).
    telegram_linked: bool = False
    # The user's effective IANA time zone (Phase 7, D-01, D-04): their own choice, or the team
    # default `TEAM_TZ` (then `timezone_is_default` is true). Never null, so the UI never
    # hard-codes MSK. Team-visible, unlike `email`: a zone is not sensitive and tells teammates
    # what time it is for someone.
    timezone: str
    timezone_is_default: bool
    # The caller's meeting reminder switches (Phase 7, D-23): set only on the caller's own view
    # (`self_view`: `/auth/me` and every `LoginResponse`), null on every other user row.
    meeting_prefs: MeetingPrefs | None = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _derived(cls, data: Any, info: ValidationInfo) -> Any:
        """From an ORM user: derive `github_linked` and `telegram_linked` from the bound ids and
        never copy the ids themselves, and fill `email` / `email_verified` only under the
        SHOW_CONTACT context (D-04), and set `timezone` / `timezone_is_default` from the raw
        column through `timezones.effective` (D-01). A dict (built by our own code from an
        already-shown response) passes through, except that a raw id key is dropped and becomes
        its flag, and a dict without `timezone_is_default` gets both zone fields from its raw
        `timezone` (absent = the team default), so no response carries a null zone."""
        if isinstance(data, dict):
            needs_zone = "timezone_is_default" not in data
            if not needs_zone and not any(key in data for key in _LINKED_FROM):
                return data
            out = {k: v for k, v in data.items() if k not in _LINKED_FROM}
            for key, flag in _LINKED_FROM.items():
                if key in data:
                    out[flag] = data[key] is not None
            if needs_zone:
                out["timezone"], out["timezone_is_default"] = timezones.effective(
                    data.get("timezone")
                )
            return out
        fields = {
            name: getattr(data, name)
            for name in cls.model_fields
            if name not in _NOT_COPIED and hasattr(data, name)
        }
        for key, flag in _LINKED_FROM.items():
            fields[flag] = getattr(data, key, None) is not None
        fields["timezone"], fields["timezone_is_default"] = timezones.effective(
            getattr(data, "timezone", None)
        )
        if info.context and info.context.get("show_contact"):
            fields["email"] = getattr(data, "email", None)
            fields["email_verified"] = getattr(data, "email_verified_at", None) is not None
        return fields


def self_view(user: Any) -> UserResponse:
    """The caller's own `UserResponse`, with their email (D-04): `/auth/me` and every
    `LoginResponse`, with their meeting reminder switches (D-23)."""
    from ..services import meeting_service  # here: schemas import services for types only

    out = UserResponse.model_validate(user, context=SHOW_CONTACT)
    out.meeting_prefs = prefs_out(meeting_service.get_prefs(user))
    return out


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
