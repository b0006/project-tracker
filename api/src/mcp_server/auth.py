"""MCP identity: the bearer is the tracker's own `skut_` API token, and every tool acts as the
token's owner. There is no shared bot user and no fallback identity.

This module must not import `server` (the server imports the verifier from here). `_actor`
raises `AppError`s, which every tool's `mcp_adapter` turns into the model-visible `ToolError`.
"""

from __future__ import annotations

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy import select

from ..core.db import SessionLocal
from ..core.deps import touch_api_token, utcnow
from ..core.errors import AuthenticationError, PasswordChangeRequiredError
from ..core.security import hash_api_token
from ..models import ApiToken, User


class ApiTokenVerifier(TokenVerifier):
    """Bearer = the tracker's own `skut_` API token. client_id = the owner's user id. A token of a
    deactivated owner or of the built-in GitHub account (`is_system`, D-18) verifies as nothing."""

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token.startswith("skut_"):
            return None
        async with SessionLocal() as db:
            row = (
                await db.execute(
                    select(ApiToken).where(
                        ApiToken.token_hash == hash_api_token(token), ApiToken.revoked_at.is_(None)
                    )
                )
            ).scalar_one_or_none()
            if not row:
                return None
            user = await db.get(User, row.user_id)
            if not user or not user.is_active or user.is_system:
                return None
            if touch_api_token(row, utcnow()):
                await db.commit()
                # WR-01, kept symmetric with `deps._authenticate`: never trust rows read before
                # a commit. (`_actor` re-reads the owner in its own session anyway.)
                row = await db.get(ApiToken, row.id, populate_existing=True)
                if row is None or row.revoked_at is not None:
                    return None
                user = await db.get(User, row.user_id, populate_existing=True)
                if not user or not user.is_active or user.is_system:
                    return None
            return AccessToken(token=token, client_id=str(user.id), scopes=["tracker"])


def _token_user_id() -> int | None:
    """User id of the verified token on this request (None outside a request).
    Tests monkeypatch this."""
    try:
        tok = get_access_token()
    except Exception:
        return None
    if tok and tok.client_id and tok.client_id.isdigit():
        return int(tok.client_id)
    return None


async def _actor(db) -> User:
    """The token owner, active and past the forced password change. `_token_user_id` is looked
    up in this module at call time, so tests patch `src.mcp_server.auth._token_user_id`."""
    uid = _token_user_id()
    user = await db.get(User, uid) if uid is not None else None
    # D-18: the built-in GitHub account is never an MCP identity (defence in depth).
    if user is None or not user.is_active or user.is_system:
        raise AuthenticationError(
            "not_authenticated",
            "Not authenticated: use a valid personal API token (Settings → API tokens).",
        )
    if user.must_change_password:
        # D-14: a pending user can do nothing over MCP until they set their own password.
        raise PasswordChangeRequiredError(
            "password_change_required",
            "Password change required: sign in to the web UI and set your own password first.",
        )
    return user
