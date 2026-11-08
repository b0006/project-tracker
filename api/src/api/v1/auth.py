"""/api/v1/auth — login, refresh, logout, me, change-password. Forked from Skuware auth_service,
Redis-free, impersonation-free.

`login` takes `{username, password}`, where `username` is the username or the account's email
(D-05, Phase 5.1): the body, the response, the rate limits and the error codes are unchanged.

`me` and every `LoginResponse` show the caller their own email (`self_view`, D-04).

`me` and `change_password` use `get_current_user_allow_pending`, so a user who still has to set
their own password can reach them (D-14). `login`, `refresh` and `logout` take no user dependency.

Public email-link sign-in (Phase 5.1, AUTH-PL-02, D-24): `GET /options` (what the login page may
offer), `POST /email-link` (always the same 202, whether or not an account uses the address),
`POST /email-link/consume` (the link page's button) and `POST /email-link/code` (the emailed
6-digit code). They need no session. A link sign-in issues
the same token pair as a password login; only its access JWT carries `amr: "link"` and
`auth_time` (D-10). Each has a per-client limit, checked first, and a global one.

Email confirmation (Phase 5.1, AUTH-PL-05, D-20): `POST /verify-email` is public (the
`/verify-email` page's button, so it works on another device) and never signs anyone in.
`POST /verify-email/resend` needs a signed-in user (the forced-change gate applies). Both are
limited per client, and resend also per user (D-12).

Self-registration (Phase 5.1, AUTH-PL-04..06, D-28): `POST /register` is public (the `/group12`
page). The GitHub org gate runs with no DB session open: validate (no DB), Argon2 in a thread,
GitHub through the `github_client()` seam (tests replace it), then the one transaction, the
commit and a session. It fails closed (503 `registration_unavailable`) on any GitHub problem.
Limited per client, for all clients together and per GitHub login (D-30).

Refresh JWTs are single-use and logout denylists the presented one (WR-02, ADR 0012).
"""

from __future__ import annotations

import asyncio
import time
import uuid
from contextlib import AbstractAsyncContextManager
from datetime import datetime

import jwt
from fastapi import APIRouter, Cookie, Depends, Request, Response
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.db import get_db
from ...core.deps import (
    get_current_user,
    get_current_user_allow_pending,
    get_link_auth_time,
    link_window_open,
)
from ...core.errors import AuthenticationError, RateLimitedError
from ...core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
)
from ...integrations.github_client import GitHubClient
from ...models import User
from ...schemas import (
    AuthOptionsResponse,
    ChangePasswordRequest,
    EmailLinkAccepted,
    EmailLinkCodeRequest,
    EmailLinkConsumeRequest,
    EmailLinkRequest,
    LoginRequest,
    LoginResponse,
    RefreshResponse,
    RegisterRequest,
    UserResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
    VerifyResendAccepted,
)
from ...schemas.auth import self_view
from ...services import auth_service, registration_service, signin_service, user_service

router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        value=token,
        max_age=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        domain=settings.COOKIE_DOMAIN or None,
        path="/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        path="/",
        domain=settings.COOKIE_DOMAIN or None,
    )


def _login_global_key() -> str:
    """One bucket for every client (slowapi passes no request to a key function without one)."""
    return "login-global"


def _email_link_global_key() -> str:
    return "email-link-global"


def _link_spend_global_key() -> str:
    return "link-spend-global"


# Spending a link by its token and by its code share one bucket per client and one for all
# clients (IN-01): slowapi scopes a plain limit to its endpoint, which would double both.
LINK_SPEND_SCOPE = "link-spend"
LINK_SPEND_GLOBAL_SCOPE = "link-spend-global"


def _register_global_key() -> str:
    return "register-global"


def _check_register_login_cap(login: str) -> None:
    """At most `REGISTER_PER_LOGIN_RATE_LIMIT` registration attempts per GitHub login, from all
    clients together (D-30, T-05.1-72). `login` is the cleaned one (no `@`); lower-cased here, so
    `IVAN-DEV`, `@ivan-dev` and `ivan-dev` share one count. Counted on slowapi's own strategy and
    storage, so `limiter.reset()` clears it. 429 `rate_limited` when spent."""
    if not limiter.enabled:
        return
    item = parse(settings.REGISTER_PER_LOGIN_RATE_LIMIT)
    if not limiter.limiter.hit(item, "register-login", login.lower()):
        raise RateLimitedError()


def github_client() -> AbstractAsyncContextManager[GitHubClient | None]:
    """The server's GitHub client for the registration gate, or None without `GITHUB_TOKEN`
    (then registration is 503, D-29). Tests replace this with a client on
    `httpx.MockTransport`; nothing here ever reaches the real GitHub in a test."""
    return GitHubClient.maybe(settings)


# The one answer to every email-link request (D-07): byte for byte the same whether or not an
# account uses the address, a cap was reached or mail is disabled.
EMAIL_LINK_ACCEPTED = EmailLinkAccepted(
    message="If an account uses this address, we sent a sign-in link. It works for 15 minutes."
)


def _issue_session(
    response: Response,
    user: User,
    *,
    amr: str | None = None,
    auth_time: datetime | None = None,
) -> LoginResponse:
    """The access JWT, the refresh cookie and the caller's own record: what every sign-in
    returns. `amr`/`auth_time` go on the access JWT only (D-10)."""
    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version, amr=amr, auth_time=auth_time
    )
    refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, refresh)
    return LoginResponse(access_token=access, expires_in=access_ttl, user=self_view(user))


@router.post("/login", response_model=LoginResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
# WR-09: all clients together, so many addresses cannot keep Argon2 (64 MiB each) busy. Read per
# request, so tests can lower it.
@limiter.limit(lambda: settings.LOGIN_GLOBAL_RATE_LIMIT, key_func=_login_global_key)
async def login(
    request: Request,
    response: Response,
    data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    # The identifier is a username or an email (D-05), both matched case-insensitively (D-19).
    # One containing `@` is tried as an email first, then as a username, so a legacy username
    # with `@` still signs in. Either way exactly one Argon2 verify follows (a dummy one for an
    # unknown identifier), so the response does not reveal which lookup found the account.
    ident = data.username
    user = await user_service.get_user_by_email_ci(db, ident) if "@" in ident else None
    if user is None:
        user = await user_service.get_user_by_username_ci(db, ident)
    # WR-09: end the read before Argon2. Under BEGIN IMMEDIATE the session holds the SQLite write
    # lock for its whole transaction. commit, not rollback: expire_on_commit=False keeps `user`
    # loaded, while a rollback would expire it.
    await db.commit()
    # Raises invalid_credentials / account_deactivated.
    user = await auth_service.check_credentials(user, data.password)
    return _issue_session(response, user)


@router.get("/options", response_model=AuthOptionsResponse)
async def get_auth_options() -> AuthOptionsResponse:
    """Public (D-15, D-29): whether the login page offers the email link and whether `/group12`
    shows the registration form. Advisory only; every route enforces its own rules."""
    return AuthOptionsResponse(
        email_login=settings.email_backend != "disabled",
        password_login=True,
        registration=bool(settings.GITHUB_TOKEN.strip() and settings.GITHUB_ORG.strip()),
    )


@router.post("/register", status_code=201, response_model=LoginResponse)
@limiter.limit(lambda: settings.REGISTER_GLOBAL_RATE_LIMIT, key_func=_register_global_key)
# Per client, closest to the function so slowapi checks it before the global bucket (D-30).
@limiter.limit(lambda: settings.REGISTER_RATE_LIMIT)
async def register(
    request: Request,
    response: Response,
    data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Public (D-28): a teammate in the GitHub org creates their own member account and is
    signed in at once (201 with the refresh cookie). A confirmation mail goes to the email and
    every active lead gets a bell notice. 403 `not_org_member`, 503 `registration_unavailable`
    (fail closed), 409 `github_account_taken` / `username_taken` / `email_taken` /
    `telegram_taken`, and the field codes of D-19."""
    # Limits, in this order, each 429 `rate_limited` (D-30): per client address
    # (`REGISTER_RATE_LIMIT`), for all clients together (`REGISTER_GLOBAL_RATE_LIMIT`), then, once
    # the body is valid, per GitHub login (`REGISTER_PER_LOGIN_RATE_LIMIT`). All three come before
    # Argon2 and any GitHub request; a body that fails validation spends no per-login attempt.
    # (A comment, not the docstring: the docstring is the OpenAPI description.)
    inp = registration_service.validate(data)
    _check_register_login_cap(inp.github_login)
    prepared = await registration_service.hash_password(inp)
    # No statement has run on `db` yet, so no transaction (and no SQLite write lock) is open
    # while GitHub answers (the network rule, T-05.1-61).
    async with github_client() as client:
        identity = await registration_service.check_github(client, inp.github_login)
    now = auth_service.utcnow()
    user = await registration_service.create_member(db, prepared, identity, now=now)
    await db.commit()
    return _issue_session(response, user)


@router.post("/email-link", status_code=202, response_model=EmailLinkAccepted)
@limiter.limit(lambda: settings.EMAIL_LINK_GLOBAL_RATE_LIMIT, key_func=_email_link_global_key)
# Per client, closest to the function so slowapi checks it before the global bucket (D-12).
@limiter.limit(lambda: settings.EMAIL_LINK_RATE_LIMIT)
async def request_email_link(
    request: Request,
    data: EmailLinkRequest,
    db: AsyncSession = Depends(get_db),
) -> EmailLinkAccepted:
    """Public (D-07): email a 15-minute sign-in link and a 6-digit code to the address's account.
    The answer is always this 202 with the same body, so it never tells whether the address has an
    account. The mail is only queued, and every answer is padded to the same minimum time, so the
    timing does not tell either."""
    started = time.monotonic()
    await signin_service.request_email_link(db, email=data.email, now=auth_service.utcnow())
    await db.commit()
    # WR-03: a live account costs a few more DB statements than an unknown address; the floor
    # hides the difference. Read per request, so tests can lower it.
    remaining = settings.EMAIL_LINK_MIN_RESPONSE_SECONDS - (time.monotonic() - started)
    if remaining > 0:
        await asyncio.sleep(remaining)
    return EMAIL_LINK_ACCEPTED


@router.post("/email-link/consume", response_model=LoginResponse)
@limiter.shared_limit(
    lambda: settings.LINK_SPEND_GLOBAL_RATE_LIMIT,
    scope=LINK_SPEND_GLOBAL_SCOPE,
    key_func=_link_spend_global_key,
)
@limiter.shared_limit(lambda: settings.LINK_SPEND_RATE_LIMIT, scope=LINK_SPEND_SCOPE)
async def consume_email_link(
    request: Request,
    response: Response,
    data: EmailLinkConsumeRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Public (D-09): spend a sign-in link (the link page's button) and sign in. Every refusal is
    400 `invalid_link`."""
    now = auth_service.utcnow()
    user = await signin_service.consume_link(db, token=data.token, now=now)
    await db.commit()
    return _issue_session(response, user, amr="link", auth_time=now)


@router.post("/email-link/code", response_model=LoginResponse)
@limiter.shared_limit(
    lambda: settings.LINK_SPEND_GLOBAL_RATE_LIMIT,
    scope=LINK_SPEND_GLOBAL_SCOPE,
    key_func=_link_spend_global_key,
)
@limiter.shared_limit(lambda: settings.LINK_SPEND_RATE_LIMIT, scope=LINK_SPEND_SCOPE)
async def sign_in_with_code(
    request: Request,
    response: Response,
    data: EmailLinkCodeRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Public (D-09): sign in with the 6-digit code from the email. Every refusal is 400
    `invalid_link`; a wrong code is counted (5 kill the link) even though the answer is an
    error."""
    now = auth_service.utcnow()
    try:
        user = await signin_service.sign_in_with_code(db, email=data.email, code=data.code, now=now)
    except signin_service.InvalidLinkAfterWriteError:
        await db.commit()  # keep the wrong code's attempts + 1, or the cap never bites
        raise
    await db.commit()
    return _issue_session(response, user, amr="link", auth_time=now)


@router.post("/verify-email", response_model=VerifyEmailResponse)
@limiter.limit(lambda: settings.VERIFY_EMAIL_RATE_LIMIT)
async def verify_email(
    request: Request,
    data: VerifyEmailRequest,
    db: AsyncSession = Depends(get_db),
) -> VerifyEmailResponse:
    """Public (D-20): spend a confirmation link and mark the address confirmed. Issues no token
    and sets no cookie. Every refusal is 400 `invalid_link`."""
    await signin_service.verify_email(db, token=data.token, now=auth_service.utcnow())
    await db.commit()
    return VerifyEmailResponse(email_verified=True)


@router.post("/verify-email/resend", status_code=202, response_model=VerifyResendAccepted)
@limiter.limit(lambda: settings.VERIFY_EMAIL_RATE_LIMIT)
async def resend_verification(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> VerifyResendAccepted:
    """Queue a new confirmation mail for the caller's own unconfirmed email (D-20). 409
    `email_missing` / `email_already_verified`; 429 `rate_limited` after 3 in an hour."""
    await signin_service.resend_verification(db, user=current_user, now=auth_service.utcnow())
    await db.commit()
    return VerifyResendAccepted(message="We sent a new confirmation link. It works for 48 hours.")


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    response: Response,
    db: AsyncSession = Depends(get_db),
    refresh_token: str | None = Cookie(None, alias=settings.REFRESH_TOKEN_COOKIE_NAME),
) -> RefreshResponse:
    """Spend the refresh cookie and issue a new access AND refresh JWT. The old refresh JWT is
    denylisted with its successor's jti. Reusing it after the grace window revokes every session
    of the user only if that successor has been used too; otherwise only this browser must sign
    in again (WR-02, WR-31)."""
    if not refresh_token:
        raise AuthenticationError("not_authenticated", "Missing refresh token.")
    try:
        payload = decode_token(refresh_token)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("invalid_token", "Invalid refresh token.") from exc
    try:
        grant = await auth_service.spend_refresh_token(db, payload, successor_jti=str(uuid.uuid4()))
    except auth_service.RefreshRefusedAfterWriteError:
        await db.commit()  # keep the token_version bump / the cancelled successor
        raise
    await db.commit()
    user = grant.user

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    new_refresh, _, _ = create_refresh_token(
        user.id, user.username, user.name, user.token_version, jti=grant.jti
    )
    _set_refresh_cookie(response, new_refresh)

    return RefreshResponse(access_token=access, expires_in=access_ttl)


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Clear the cookie and denylist the refresh JWT it held, so a copy of it stops working.
    Other devices keep their sessions."""
    # Read from the request, not a `Cookie()` parameter: the browser sends it by itself, and a
    # declared parameter would change the generated client's `logout()` signature.
    raw = request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)
    await auth_service.revoke_refresh_token(db, raw)
    await db.commit()
    _clear_refresh_cookie(response)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user_allow_pending)) -> UserResponse:
    return self_view(current_user)


@router.post("/change-password", response_model=LoginResponse)
@limiter.limit(settings.LOGIN_RATE_LIMIT)
async def change_password(
    request: Request,
    response: Response,
    data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user_allow_pending),
    auth_time: datetime | None = Depends(get_link_auth_time),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Change the caller's own password (D-12). A wrong current password is a 400
    `invalid_current_password`, never a 401, so the UI does not treat it as a dead session.

    Forgot password (D-10): within 15 minutes of an email-link sign-in (the access JWT's `amr` is
    "link" and its `auth_time` is fresh) `current_password` may be left out. That is also how a
    user with a pending forced change who signed in by a lead's link sets a password without the
    temporary one. A password session, a refreshed token or an API token always needs it. The new
    tokens carry no `amr`, so the window closes on use, and the user's unused sign-in links are
    cancelled (A3).
    Returns a fresh access token and rotates the refresh cookie. If a lead reset, another password
    change or a deactivation lands while the new password is hashed, nothing is written and the
    answer is 401 `session_revoked` (or `account_deactivated`)."""
    # WR-32: end the auth lookup's transaction (and with it the BEGIN IMMEDIATE write lock) before
    # the three Argon2 runs. commit, not rollback: expire_on_commit=False keeps `current_user`
    # loaded, while a rollback would expire it.
    await db.commit()
    # The window is judged once, at arrival (the same clock that stamped `auth_time`), so the
    # Argon2 time below cannot close it mid-request.
    now = auth_service.utcnow()
    prepared = await user_service.prepare_password_change(
        user=current_user,
        current_password=data.current_password,
        new_password=data.new_password,
        skip_current=link_window_open(auth_time, now),
    )
    user = await user_service.apply_password_change(db, prepared, now=now)
    await db.commit()
    await db.refresh(user)

    access, _, access_ttl = create_access_token(
        user.id, user.username, user.name, user.token_version
    )
    new_refresh, _, _ = create_refresh_token(user.id, user.username, user.name, user.token_version)
    _set_refresh_cookie(response, new_refresh)
    return LoginResponse(
        access_token=access,
        expires_in=access_ttl,
        user=self_view(user),
    )
