"""SkuTickr API entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from .api.v1 import calendar_feed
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


# Request paths that carry a secret: `/mcp/t/<skut_ token>/` (above) and the calendar feed,
# `/api/v1/calendar/<ulcal_ token>.ics` (Phase 7, A12; the authed `/api/v1/calendar/feed` lines
# go too, they carry nothing worth keeping).
_TOKEN_PATHS = ("/mcp/t/", "/api/v1/calendar/")


class _DropTokenPaths(logging.Filter):
    """Drops uvicorn access lines whose path carries a token (the MCP URL token and the
    calendar feed token are both in the path)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        return not any(path in message for path in _TOKEN_PATHS)


logging.getLogger("uvicorn.access").addFilter(_DropTokenPaths())

# Built once at import so `mcp.session_manager` exists before the lifespan runs.
_mcp_app = _TokenInPath(build_mcp_app())


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Path(settings.ATTACHMENTS_DIR).mkdir(parents=True, exist_ok=True)

    # Bootstrap hint: if there are no users yet, print a friendly how-to on every start. The
    # built-in `github` account (migration 0012, D-18) is not a person, so it does not count.
    from sqlalchemy import func, select

    from .core.db import SessionLocal
    from .models import User

    async with SessionLocal() as db:
        count = (
            await db.execute(
                select(func.count()).select_from(User).where(User.is_system.is_(False))
            )
        ).scalar_one()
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
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    # The calendar feed's 429 is never cached either (R1 IN-03). The path is only compared,
    # never logged: it carries the feed token.
    feed = request.url.path.startswith(calendar_feed.FEED_PATH_PREFIX)
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        # `code` joins the `{detail, code}` envelope every other error has (A11, additive).
        content={"detail": f"Rate limit exceeded: {exc.detail}", "code": "rate_limited"},
        headers=calendar_feed.NO_STORE if feed else None,
    )


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    """Every domain error reaches REST clients as `{detail, code}` with its status (D-07), plus the
    error's additive `extra` fields (ADR 0015), which can never override `detail` or `code`."""
    headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
    return JSONResponse(
        status_code=exc.status_code,
        content={**exc.extra, "detail": exc.detail, "code": exc.code},
        headers=headers,
    )


# WR-API-01: a FastAPI/Pydantic validation failure keeps the `{detail, code}` contract too. The
# code is the domain code the service would raise for that field when there is one (the UI error
# map reads only `code`), else `invalid_input`. Keyed by the field name right after the location
# (`body`, `path`, `query`): `("path", "ticket_ref")`, `("body", "add", 3)`, `("body", "username")`.
_VALIDATION_FIELD_CODES = {
    "ticket_ref": "invalid_ticket_key",
    "cycle": "invalid_cycle_key",
    "add": "invalid_plan",
    "remove": "invalid_plan",
    "username": "username_invalid",
    "new_password": "password_too_short",
}
_VALIDATION_DETAIL_MAX = 5  # field messages joined into `detail`
# Report sections over the schema cap are the service's `report_too_long` too (D-09).
_REPORT_SECTIONS = {"done", "planned", "problems"}


def _validation_code(errs: list[dict]) -> str:
    for err in errs:
        loc = err.get("loc") or ()
        field = loc[1] if len(loc) > 1 else None
        if isinstance(field, str) and field in _VALIDATION_FIELD_CODES:
            return _VALIDATION_FIELD_CODES[field]
        if field in _REPORT_SECTIONS and err.get("type") == "string_too_long":
            return "report_too_long"
        # A label list over the schema's hard cap, in a ticket body, a patch or a bulk item
        # (`items.3.labels`). A null or a non-list stays `invalid_input`.
        if "labels" in loc[1:] and err.get("type") in ("too_long", "value_error"):
            return "invalid_labels"
        # A ТЗ refs list over the schema's hard cap (Phase 5.3 D-10), anywhere it appears; a null
        # stays `invalid_input` (optional, not nullable).
        if "tz_refs" in loc[1:] and err.get("type") == "too_long":
            return "invalid_tz_refs"
        # A ticket's `depends_on` over the schema's hard cap (Phase 9 D-15). Only ticket bodies
        # cap `depends_on` (the phase fields have no `max_length`); a null stays `invalid_input`.
        if "depends_on" in loc[1:] and err.get("type") == "too_long":
            return "too_many_dependencies"
    return "invalid_input"


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    """`{detail, code, errors}`: `detail` is one readable line, `errors` the per-field list
    (`loc`, `msg`, `type`; never the submitted input)."""
    errs = [
        {"loc": list(e.get("loc", ())), "msg": str(e.get("msg", "")), "type": str(e.get("type"))}
        for e in exc.errors()
    ]
    parts = [
        f"{'.'.join(str(p) for p in e['loc'][1:]) or e['loc'][0]}: {e['msg']}"
        for e in errs[:_VALIDATION_DETAIL_MAX]
        if e["loc"]
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "; ".join(parts) or "The request is not valid.",
            "code": _validation_code(errs),
            "errors": errs,
        },
    )


_default_openapi = app.openapi


def _openapi() -> dict:
    """Document the 422 body the handler above really sends (FastAPI's default component says
    `detail` is the error list)."""
    if app.openapi_schema is None:
        schema = _default_openapi()
        comps = schema.get("components", {}).get("schemas", {})
        # Bodies a handler reads by hand (the roadmap and ТЗ imports, WR-04) keep their typed
        # components.
        from .api.v1 import roadmap, tz

        for module in (roadmap, tz):
            for name, component in module.openapi_components().items():
                comps.setdefault(name, component)
        if "HTTPValidationError" in comps:
            comps["HTTPValidationError"] = {
                "title": "HTTPValidationError",
                "type": "object",
                "required": ["detail", "code"],
                "properties": {
                    "detail": {"title": "Detail", "type": "string"},
                    "code": {"title": "Code", "type": "string"},
                    "errors": {
                        "title": "Errors",
                        "type": "array",
                        "items": {"$ref": "#/components/schemas/ValidationError"},
                    },
                },
            }
    return app.openapi_schema


app.openapi = _openapi  # type: ignore[method-assign]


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
