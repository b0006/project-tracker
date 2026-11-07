"""Custom SQLAlchemy column types.

`UTCDateTime` (D-28): SQLite has no timezone-aware datetime storage, so `DateTime(timezone=True)`
reads back naive datetimes, and `aware - naive` raises TypeError. This type normalises on the
way in (naive is taken as UTC, aware is converted to UTC) and always returns aware UTC values.
Use it for new and changed timestamp columns.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
