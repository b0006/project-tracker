from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin
from .user import User


class TicketAssignee(Base):
    """M2M join between tickets and users (ticket can have 0..N assignees)."""

    __tablename__ = "ticket_assignees"

    ticket_id: Mapped[int] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Ticket(Base, TimestampMixin):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    body_md: Mapped[str] = mapped_column(Text, default="", nullable=False)
    area: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(10), nullable=False, default="MEDIUM")
    type: Mapped[str] = mapped_column(String(20), nullable=False, default="TASK")
    reporter_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=False, index=True
    )
    labels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Current-cycle pointer (D-08, D-15); the history lives in cycle_tickets. No `ondelete`: an
    # inline REFERENCES option is not reflected on SQLite, so `alembic check` would drift
    # (migration 0009). Cycles are never deleted. Written only by cycle_service.
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("cycles.id"), nullable=True, index=True)
    # The ticket's roadmap phase (Phase 5.2, D-05). No `ondelete`, for the same reason as
    # `cycle_id` (see the docstring of the roadmap migration, `…_roadmap.py`): a phase that still
    # holds tickets cannot be deleted (409 `phase_has_tickets`, then the FK itself).
    phase_id: Mapped[int | None] = mapped_column(ForeignKey("phases.id"), nullable=True, index=True)

    assignees: Mapped[list[User]] = relationship(
        User,
        secondary="ticket_assignees",
        lazy="selectin",
    )

    __table_args__ = (Index("ix_tickets_status_updated", "status", "updated_at"),)

    @property
    def label_list(self) -> list[str]:
        """`labels` for a response, whatever is stored (WR-R2-02): a JSON `null` written by a
        `{"labels": null}` patch before CR-API-01, or any other non-list, reads as [], and
        non-string items are skipped, so one bad row can never make a list endpoint 500. Every
        REST and MCP serializer reads this, never `labels` directly."""
        if not isinstance(self.labels, list):
            return []
        return [x for x in self.labels if isinstance(x, str)]
