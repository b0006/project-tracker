from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, false, text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Kept as typed for display. Uniqueness is case-insensitive via uq_users_username_lower.
    username: Mapped[str] = mapped_column(String(320), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Chosen avatar color as a 7-char hex string (`#faad14`). NULL = fall back to
    # deterministic hash from the display name in the UI.
    avatar_color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    # 'lead' | 'member' exactly (lowercase); enforced by ck_users_role.
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default="member", server_default="member"
    )
    # Set on accounts created or reset with a temporary password.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    # Bumped to revoke every token issued before; tokens carry it as the `tv` claim.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # GitHub identity (D-19, migration 0012): the handle as typed, unique case-insensitively
    # (uq_users_github_login_lower), and the numeric GitHub id bound from the first delivery.
    github_login: Mapped[str | None] = mapped_column(String(64), nullable=True)
    github_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The built-in `github` account (D-18): the actor of GitHub-driven changes. It never logs in
    # (unusable password hash) and is found by this flag, never by its username.
    is_system: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    # Must match migrations 0006 and 0012 exactly.
    __table_args__ = (
        CheckConstraint("role IN ('lead', 'member')", name="ck_users_role"),
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
        Index("uq_users_github_login_lower", text("lower(github_login)"), unique=True),
        Index("uq_users_github_user_id", "github_user_id", unique=True),
    )
