"""SkuTickr API entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from .api.v1 import router as api_v1_router
from .api.v1.auth import limiter
from .core.config import settings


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
        print("SkuTickr: no users exist yet. Create the first one with:")
        print("  docker exec -it skutickr-api python -m src.cli create-user \\")
        print("    --email you@example.com --name 'You' --password 'YourPass123!'")
        print("Or seed demo users + tickets with:")
        print("  docker exec -it skutickr-api python -m src.cli seed")
        print("=" * 72)

    yield


app = FastAPI(
    title="SkuTickr API",
    description="Internal ticket tracker — single access level, no roles.",
    version="0.1.0",
    lifespan=lifespan,
)

app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(_request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": f"Rate limit exceeded: {exc.detail}"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,  # refresh cookie needs this
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_v1_router, prefix="/api/v1")
