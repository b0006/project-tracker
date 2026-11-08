"""Public sign-in options, the email-link sign-in bodies and the email confirmation bodies
(Phase 5.1, D-07, D-09, D-15, D-20, D-29)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AuthOptionsResponse(BaseModel):
    """What the login and registration pages may offer. Advisory: every route still enforces
    its own rules (registration fails closed even when `registration` is true)."""

    email_login: bool
    password_login: bool = True
    registration: bool


class EmailLinkRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)


class EmailLinkAccepted(BaseModel):
    """The one answer to every email-link request, whether or not an account uses the address."""

    message: str


class EmailLinkConsumeRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class EmailLinkCodeRequest(BaseModel):
    email: str = Field(min_length=1, max_length=320)
    code: str = Field(pattern=r"^[0-9]{6}$")


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class VerifyEmailResponse(BaseModel):
    """A confirmed address. Confirming never signs anyone in."""

    email_verified: bool


class VerifyResendAccepted(BaseModel):
    """A new confirmation mail is queued for the caller's own address."""

    message: str
