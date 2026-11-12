from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .auth import UserResponse

# 7-char hex with leading hash, e.g. `#faad14`. Pass empty string / null to reset.
HEX_COLOR_RE = r"^#[0-9a-fA-F]{6}$"

# A loose request bound above user_service.EMAIL_MAX (320), so a 321-character address reaches the
# service and gets the stable `email_invalid` code instead of a 422.
EMAIL_FIELD_MAX = 400


class UserCreateRequest(BaseModel):
    # Unknown keys are a 422, like UserPatchRequest: `can_assign` in particular is not taken here
    # (D-12, new accounts are plain members), and a script that sends it learns so (IN-03).
    model_config = {"extra": "forbid"}

    # The new-username rule (2-32 of [A-Za-z0-9._-]) is checked in user_service so the client
    # gets the `username_invalid` code, including for an empty or blank name (no min_length here).
    # No password: the server generates a temporary one (D-10).
    username: str = Field(max_length=64)
    name: str = Field(min_length=1, max_length=200)
    role: Literal["lead", "member"] = "member"
    # Optional GitHub handle (D-19). Cleaned and checked in user_service (a leading `@` and
    # surrounding spaces are dropped), so the client gets `github_login_invalid`.
    github_login: str | None = Field(default=None, max_length=64)
    # Invite the handle to the org once the account is saved (D-20). Needs a handle.
    send_invite: bool = False
    # Optional contact details (D-02). Cleaned and checked in user_service, so the client gets
    # `email_invalid` / `telegram_invalid` (the caps here are loose bounds, like `username`'s).
    # The email is stored unverified and no mail is sent.
    email: str | None = Field(default=None, max_length=EMAIL_FIELD_MAX)
    telegram_handle: str | None = Field(default=None, max_length=40)


class InviteResult(BaseModel):
    """The org invite's outcome (D-20). `reason` is set only for `failed`: `user_not_found`,
    `forbidden`, `rate_limited`, `no_token` (no `GITHUB_TOKEN` on the server) or `other`."""

    status: Literal["invited", "already_member", "failed"]
    reason: str | None = None


class TemporaryPasswordResponse(BaseModel):
    """The only response that ever carries a temporary password. Shown once. `invite` is set
    only when the create asked for one (`send_invite`)."""

    user: UserResponse
    temporary_password: str
    invite: InviteResult | None = None


class UserPatchResponse(UserResponse):
    """`PATCH /users/{id}`: the user, plus the org invite's outcome when one was asked for."""

    invite: InviteResult | None = None


class UserPatchRequest(BaseModel):
    """Profile fields only (SEC-01). There is no password or is_active field, and unknown fields
    are a 422: your own password goes through POST /auth/change-password, someone else's through
    the lead reset."""

    model_config = {"extra": "forbid"}

    # No min_length: an empty or blank rename reaches user_service and gets `username_invalid`.
    username: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    # Explicitly-null value clears the picked color (fall back to hash in UI).
    avatar_color: str | None = Field(default=None, pattern=HEX_COLOR_RE)
    # Lead only, even on your own account (D-19). An explicit null or "" clears the handle and
    # the bound GitHub id; any change of handle clears the bound id too.
    github_login: str | None = Field(default=None, max_length=64)
    # Lead only: invite the (resulting) handle to the org after the save (D-20).
    send_invite: bool = False
    # Self or lead (D-01, D-02). An explicit null or "" clears the field. Any real email change
    # stores the address unverified (A3).
    email: str | None = Field(default=None, max_length=EMAIL_FIELD_MAX)
    telegram_handle: str | None = Field(default=None, max_length=40)
    # Self or lead (Phase 7, D-03): an IANA zone name. An explicit null resets to the team
    # default, as does the team zone itself. The cap is a loose bound so the service answers the
    # stable `invalid_timezone` (core/timezones.normalise_zone) instead of a 422 schema error.
    timezone: str | None = Field(default=None, max_length=200)
    # Lead only, even on your own account (Phase 8, D-06a): the sub-lead flag. Optional but not
    # nullable (the TicketPatch style): absent leaves it, an explicit null is a 422.
    can_assign: bool = Field(default=None)
    # The proof a change of your OWN email needs (D-03). Checked, never stored.
    current_password: str | None = Field(default=None, min_length=1, max_length=200)


class RoleChangeRequest(BaseModel):
    """PATCH /users/{id}/role. The schema advertises `lead | member` to the generated client, but
    the value is checked in `user_service.set_role`, after the lead check: a member gets
    `forbidden` before any validation error, the same as over MCP (ROLE-02). A lead sending any
    other value gets 400 `role_invalid`."""

    model_config = {"extra": "forbid"}

    role: str = Field(max_length=16, json_schema_extra={"enum": ["lead", "member"]})
