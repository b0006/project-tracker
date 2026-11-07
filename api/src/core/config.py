"""Runtime configuration. All values come from environment variables."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- JWT ---
    JWT_SECRET: str = Field(default="dev-insecure-change-me")
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_HOURS: int = 12
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # --- Database ---
    DATABASE_URL: str = "sqlite+aiosqlite:////data/skutickr.db"

    # --- Attachments ---
    ATTACHMENTS_DIR: str = "/data/attachments"
    MAX_UPLOAD_SIZE_BYTES: int = 25 * 1024 * 1024

    # --- CORS ---
    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # --- Refresh token cookie ---
    REFRESH_TOKEN_COOKIE_NAME: str = "skutickr_refresh_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_DOMAIN: str = ""

    # --- Rate limiting ---
    LOGIN_RATE_LIMIT: str = "5/minute"
    # Public CSP violation sink (POST /api/v1/csp-report), per client address.
    CSP_REPORT_RATE_LIMIT: str = "60/minute"

    # --- MCP (Model Context Protocol) endpoint at /mcp ---
    # Public URL of the API (issuer / resource URL the MCP auth metadata advertises).
    PUBLIC_API_URL: str = "http://localhost:8100"
    # Public URL of the web UI, used for ticket links returned by MCP tools.
    PUBLIC_UI_URL: str = "http://localhost:5173"
    # DNS-rebinding protection: comma-separated Host values and Origin values the
    # MCP endpoint accepts. Add your domain in prod (e.g. "tracker.example.com").
    MCP_ALLOWED_HOSTS: str = "localhost:8100,127.0.0.1:8100,test"
    MCP_ALLOWED_ORIGINS: str = "http://localhost:8100,http://localhost:5173,https://claude.ai"

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


settings = Settings()
