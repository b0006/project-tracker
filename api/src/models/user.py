from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Index,
    Integer,
    String,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.types import UTCDateTime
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
    # Lead-set (Phase 8, D-02, D-06): a member with it is a sub-lead and may assign others.
    can_assign: Mapped[bool] = mapped_column(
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
    # Contact details (Phase 5.1, migration 0015). `email` is the optional second sign-in
    # identifier (D-05), stored trimmed as typed and unique case-insensitively
    # (uq_users_email_lower); `email_verified_at` is set once the owner proved the inbox.
    # `telegram_handle` is stored without the leading `@` (uq_users_telegram_lower).
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    telegram_handle: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # When the user registered themselves at the team's registration link (D-27); NULL for
    # accounts a lead created.
    self_registered_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # The Telegram binding (Phase 6, D-01, migration 0017), set only by the bot on a valid
    # `/start` token: the private chat id (unique where set, uq_users_telegram_chat_id; it never
    # leaves the server), the username Telegram reported then (display only) and when. A bound
    # user gets DMs while `telegram_notify` is on. `telegram_handle` above stays a hint only.
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_username: Mapped[str | None] = mapped_column(String(32), nullable=True)
    telegram_linked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    telegram_notify: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    # The user's IANA time zone (Phase 7, D-01, migration 0020): NULL = the team default
    # (`settings.TEAM_TZ`). Written only through `core.timezones.stored` and read only through
    # `core.timezones.effective`, never raw (a name a tzdata update dropped reads as the default).
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # The meeting reminder switches (Phase 7, D-23, migration 0020): the 24-hour and the
    # 15-minute reminder (each off on every channel, the bell and Telegram), and whether the
    # 15-minute one goes out through the Telegram quiet hours. Change notices (created, moved,
    # cancelled) are not switchable. Read and written through `meeting_service.get_prefs` /
    # `set_prefs`.
    meeting_remind_24h: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    meeting_remind_15m: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    meeting_15m_quiet_bypass: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    # Must match migrations 0006, 0012, 0015, 0017 and 0020 exactly.
    __table_args__ = (
        CheckConstraint("role IN ('lead', 'member')", name="ck_users_role"),
        Index("uq_users_username_lower", text("lower(username)"), unique=True),
        Index("uq_users_github_login_lower", text("lower(github_login)"), unique=True),
        Index("uq_users_github_user_id", "github_user_id", unique=True),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
        Index("uq_users_telegram_lower", text("lower(telegram_handle)"), unique=True),
        Index("uq_users_telegram_chat_id", "telegram_chat_id", unique=True),
    )
