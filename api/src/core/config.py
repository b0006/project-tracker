"""Runtime configuration. All values come from environment variables."""
from __future__ import annotations

from typing import List, Literal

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
    CORS_ORIGINS: List[str] = ["http://localhost:5173"]

    # --- Refresh token cookie ---
    REFRESH_TOKEN_COOKIE_NAME: str = "skutickr_refresh_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"
    COOKIE_DOMAIN: str = ""

    # --- Rate limiting ---
    LOGIN_RATE_LIMIT: str = "5/minute"

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


settings = Settings()
