"""The one way the worker turns an exception into a stored or logged error line (IN-03).

Both the inbox (`github_deliveries.error`) and the scheduler (`scheduled_runs.error`, shown to the
lead by `GET /system/jobs`) store `describe_error(exc)`, never `repr(exc)`: a SQLAlchemy error's
repr carries `[SQL: …] [parameters: …]` (report text, payload values) and a validation error's
carries the input.
"""

from __future__ import annotations

from pydantic import ValidationError
from sqlalchemy.exc import StatementError

ERROR_MAX_CHARS = 500


def describe_error(exc: BaseException) -> str:
    """A single-line description of `exc` of at most `ERROR_MAX_CHARS` characters that carries no
    payload text: validation errors keep only field paths and error types, database errors only
    the driver message (never the SQL parameters)."""
    if isinstance(exc, ValidationError):
        parts = [
            f"{'.'.join(str(p) for p in e['loc'])}: {e['type']}"
            for e in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
        detail = f"{exc.error_count()} validation error(s): " + "; ".join(parts)
    elif isinstance(exc, StatementError):
        detail = str(exc.orig) if exc.orig is not None else ""
    else:
        detail = str(exc)
    text = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
    text = "".join(c if c.isprintable() else " " for c in text)
    return " ".join(text.split())[:ERROR_MAX_CHARS]


class Interrupted(Exception):  # noqa: N818 (reads as the run's outcome in `scheduled_runs.error`)
    """A network job stopped early because the worker is shutting down (SIGTERM, WR-06). The
    scheduler records the run `failed` with this message, so the next worker retries it after
    `RETRY_AFTER` instead of waiting `STALE_RUNNING` for a `running` row a SIGKILL left behind."""

    def __init__(self) -> None:
        super().__init__("the worker stopped before the run finished")
