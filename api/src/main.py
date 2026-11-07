"""SkuTickr API entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from .api.v1 import router as api_v1_router
from .api.v1.auth import limiter
from .core.config import settings
from .core.errors import AppError
from .mcp_server import build_mcp_app, mcp


class _TokenInPath:
    """`/mcp/t/<token>/` -> `/mcp/` with `Authorization: Bearer <token>` injected.

    For MCP clients whose connector UI has a URL field but no header field. The token
    is the user's normal `skut_` API token, so revoking it in Settings kills the URL too.

    ⚠ A secret in a URL is acceptable only because uvicorn's access log is filtered
    below, and the reverse proxy must not log request paths for /mcp/t/. Do not add
    logging that prints request paths without extending that filter.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            # Under Starlette's Mount, scope["path"] is the FULL path and
            # scope["root_path"] is the mount prefix ("/mcp").
            root = scope.get("root_path", "") or ""
            path = scope.get("path", "") or ""
            rel = path.removeprefix(root)
            if rel.startswith("/t/"):
                token = rel[3:].split("/", 1)[0]
                rest = rel[3 + len(token) :] or "/"
                new_path = root + rest
                headers = [(k, v) for k, v in scope["headers"] if k != b"authorization"]
                headers.append((b"authorization", f"Bearer {token}".encode()))
                scope = dict(scope, path=new_path, raw_path=new_path.encode(), headers=headers)
        await self.app(scope, receive, send)


class _DropTokenPaths(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            return "/mcp/t/" not in record.getMessage()
        except Exception:
            return True


logging.getLogger("uvicorn.access").addFilter(_DropTokenPaths())

# Built once at import so `mcp.session_manager` exists before the lifespan runs.
_mcp_app = _TokenInPath(build_mcp_app())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Path(settings.ATTACHMENTS_DIR).mkdir(parents=True, exist_ok=True)

    # Bootstrap hint: if there are no users yet, print a friendly how-to on every start.
    from sqlalchemy import func, select

    from .core.db import SessionLocal
    from .models import User

    async with SessionLocal() as db:
        count = (await db.execute(select(func.count()).select_from(User))).scalar_one()
    if count == 0:
        print("=" * 72)
        print("Project Tracker: no users exist yet. Create the first one with:")
        print("  python -m src.cli create-user --username <you> --name '<You>' --role lead")
        print("It prints a one-time temporary password; set your own at first sign-in.")
        print("Or, in development only, seed demo users + tickets with:")
        print("  python -m src.cli seed")
        print("=" * 72)

    # ⚠ Starlette does not run a mounted sub-app's lifespan. The MCP session manager
    # MUST be entered here or /mcp fails with "Task group is not initialized".
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="SkuTickr API",
    description="Internal ticket tracker — single access level, no roles.",
    version="0.1.0",
    lifespan=lifespan,
    # Operation ids are the handler names (`list_users`, `me`, ...). The UI's generated
    # RTK Query hooks are named after them, so renaming a handler renames its hook (D-33).
    generate_unique_id_function=lambda route: route.name,
)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(_request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
    )


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    """Every domain error reaches REST clients as `{detail, code}` with its status (D-07)."""
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "code": exc.code},
        headers=headers,
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,  # refresh cookie needs this
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")

# MCP over streamable HTTP at /mcp. Bearer = the user's own `skut_` API token.
app.mount("/mcp", _mcp_app)
