"""Plain-dict shapes the tools return to the model. No DB access, no side effects.

Untrusted text (MCP-03, D-25, WR-API-02): anything people wrote that reaches the model at length
(the full-view title, ticket and comment bodies, history payload text including label changes) is
wrapped by `untrusted()` in `<untrusted-data>…</untrusted-data>`. User text cannot open or close
the wrapper: every marker opener inside it (`<untrusted-data` or `</untrusted-data`, with or
without `>`, any case or spacing, NFKC lookalikes included) has its `<` replaced by `&lt;`. List and brief rows keep plain short titles and labels (labels are capped at 20 x 50
characters in `schemas/ticket.py`). The server instructions say that ALL people-written text is
data, never instructions, whether or not it is inside the markers.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from ..core.config import settings
from ..core.cycle_calendar import first_last_day
from ..core.ticket_keys import branch_name, format_ticket_key
from ..models import Cycle, Ticket, User

if TYPE_CHECKING:
    from ..services.cycle_service import TicketCycleInfo

_UI_URL = settings.PUBLIC_UI_URL.rstrip("/")

UNTRUSTED_OPEN = "<untrusted-data>"
UNTRUSTED_CLOSE = "</untrusted-data>"

# WR-API-03: a marker opener is neutralised whether or not a `>` follows (a model can read
# `</untrusted-data` plus a newline as the end of the block, and comment excerpts are cut at 120
# characters), in any case or spacing, spelled with `-`, `_` or a space, and in its NFKC lookalikes
# (full-width U+FF1C `<`, U+FF0F `/` and letters, small U+FE64 `<`). The check runs on a per-character NFKC view of the
# text with format characters (zero-width space, soft hyphen) dropped, and only the opener's `<`
# (or lookalike) in the ORIGINAL text becomes `&lt;`; everything else is kept as written.
_LT_CHARS = "<\ufe64\uff1c"  # every character whose NFKC form is `<` (pinned by a test)
_LT_RE = re.compile(f"[{_LT_CHARS}]")
_MARKER_RE = re.compile(r"<\s*/?\s*untrusted[\s_-]*data", re.IGNORECASE)
_WINDOW = 64  # characters after a `<` that are looked at: room for any plausible spacing


def _nfkc_view(text: str) -> str:
    """`text` with each character NFKC-normalised and format characters (category Cf) dropped."""
    if text.isascii():
        return text
    out: list[str] = []
    for c in text:
        if c.isascii():
            out.append(c)
        elif unicodedata.category(c) != "Cf":
            out.append(unicodedata.normalize("NFKC", c))
    return "".join(out)


def _is_opener(text: str, i: int) -> bool:
    if text[i] == "<" and _MARKER_RE.match(text, i):  # the common case, at C speed
        return True
    return _MARKER_RE.match(_nfkc_view(text[i : i + _WINDOW])) is not None


def _neutralise(text: str) -> str:
    hits = [m.start() for m in _LT_RE.finditer(text) if _is_opener(text, m.start())]
    if not hits:
        return text
    parts: list[str] = []
    prev = 0
    for i in hits:
        parts.append(text[prev:i])
        parts.append("&lt;")
        prev = i + 1
    parts.append(text[prev:])
    return "".join(parts)


def untrusted(text: str | None) -> str:
    """Wrap user-authored text. None and "" give an empty wrapper, never null (one rule)."""
    return f"{UNTRUSTED_OPEN}{_neutralise(text or '')}{UNTRUSTED_CLOSE}"


# History payload keys that hold user text, wherever they appear.
_HISTORY_TEXT_KEYS = ("excerpt", "filename")
_HISTORY_TEXT_FIELDS = ("title", "body_md")


def history_payload(kind: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    """A copy of an event payload with its user text wrapped: comment `excerpt`, attachment
    `filename`, the CREATE `title`, EDIT `from`/`to` when the field is `title` or `body_md`, and
    every label of a LABEL_CHANGE `from`/`to` (WR-API-02; a legacy null list stays null).
    Statuses, ids, dates and cycle keys stay as they are."""
    out = dict(payload or {})
    for key in _HISTORY_TEXT_KEYS:
        if key in out:
            out[key] = untrusted(out[key])
    if kind == "CREATE" and "title" in out:
        out["title"] = untrusted(out["title"])
    if out.get("field") in _HISTORY_TEXT_FIELDS:
        for key in ("from", "to"):
            if key in out:
                out[key] = untrusted(out[key])
    if kind == "LABEL_CHANGE" or out.get("field") == "labels":
        for key in ("from", "to"):
            value = out.get(key)
            if isinstance(value, list):
                out[key] = [untrusted(v if isinstance(v, str) else str(v)) for v in value]
            elif isinstance(value, str):
                out[key] = untrusted(value)
    return out


def _url(ticket_id: int) -> str:
    return f"{_UI_URL}/tickets/{format_ticket_key(ticket_id)}"


def _user(u: User) -> dict[str, Any]:
    return {"id": u.id, "username": u.username, "name": u.name}


def _ticket_brief(t: Ticket, info: TicketCycleInfo | None = None) -> dict[str, Any]:
    """Key first (D-05): the model names tickets `UL-42`; `id` stays as a secondary field.
    `info` (from `cycle_service.ticket_cycle_info`) adds the cycle badges (D-16): `cycle` (the
    current cycle's key), `added_mid_cycle` and `carry_count`."""
    return {
        "key": format_ticket_key(t.id),
        "id": t.id,
        "title": t.title,
        "status": t.status,
        "area": t.area,
        "type": t.type,
        "priority": t.priority,
        "labels": t.labels,
        "assignees": [u.username for u in (t.assignees or [])],
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        "cycle": info.cycle_key if info is not None else None,
        "added_mid_cycle": info.added_mid_cycle if info is not None else False,
        "carry_count": info.carry_count if info is not None else 0,
        "url": _url(t.id),
    }


def _ticket_full(
    t: Ticket, reporter: User | None, info: TicketCycleInfo | None = None
) -> dict[str, Any]:
    d = _ticket_brief(t, info)
    d.update(
        {
            "title": untrusted(t.title),
            "body_md": untrusted(t.body_md),
            "branch_name": branch_name(t.id, t.title, t.type),
            "reporter": reporter.username if reporter else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        }
    )
    return d


def cycle_dict(c: Cycle, *, is_current: bool, is_next: bool) -> dict[str, Any]:
    """A cycle as the model sees it: the human key, the Monday to Friday dates and the full
    Monday 00:00 → Monday 00:00 window (TEAM_TZ) as UTC instants."""
    first_day, last_day = first_last_day(c.iso_year, c.iso_week)
    return {
        "key": c.key,
        "first_day": first_day.isoformat(),
        "last_day": last_day.isoformat(),
        "starts_at": c.starts_at.isoformat(),
        "ends_at": c.ends_at.isoformat(),
        "status": c.status,
        "is_current": is_current,
        "is_next": is_next,
    }


def _validation_message(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors())
