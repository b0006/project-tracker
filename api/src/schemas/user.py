from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .auth import USERNAME_RE

# 7-char hex with leading hash, e.g. `#faad14`. Pass empty string / null to reset.
HEX_COLOR_RE = r"^#[0-9a-fA-F]{6}$"


class UserCreateRequest(BaseModel):
    username: str = Field(pattern=USERNAME_RE, min_length=1, max_length=320)
    name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=200)


class UserPatchRequest(BaseModel):
    username: Optional[str] = Field(default=None, pattern=USERNAME_RE, min_length=1, max_length=320)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    password: Optional[str] = Field(default=None, min_length=8, max_length=200)
    is_active: Optional[bool] = None
    # Explicitly-null value clears the picked color (fall back to hash in UI).
    avatar_color: Optional[str] = Field(default=None, pattern=HEX_COLOR_RE)
