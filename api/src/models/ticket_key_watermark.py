"""The highest ticket id ever handed out (CR-GAP-01, migration 0010).

`tickets.id` has no SQLite AUTOINCREMENT, so SQLite alone would give a deleted top id to the next
insert and a published `UL-n` key (branch names, links, AI-client memory) would point at another
ticket. Adding AUTOINCREMENT needs a table rebuild, which drops the FTS triggers, so instead
`ticket_service.create_ticket` assigns the id from this one-row table inside its BEGIN IMMEDIATE
transaction. Only `ticket_service` writes it. The constraint name matches migration 0010.
"""

from __future__ import annotations

from sqlalchemy import CheckConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class TicketKeyWatermark(Base):
    __tablename__ = "ticket_key_watermark"
    __table_args__ = (CheckConstraint("id = 1", name="ck_ticket_key_watermark_one_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)  # always 1
    high_water: Mapped[int] = mapped_column(Integer, nullable=False)
