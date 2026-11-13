"""Plain-dict shapes the tools return to the model. No DB access, no side effects.

Untrusted text (MCP-03, D-25, WR-API-02): anything people wrote that reaches the model at length
(the full-view title, ticket and comment bodies, history payload text including label changes) is
wrapped by `untrusted()` in `<untrusted-data>…</untrusted-data>`. User text cannot open or close
the wrapper: every marker opener inside it (`<untrusted-data` or `</untrusted-data`, with or
without `>`, any case or spacing, NFKC lookalikes included) has its `<` replaced by `&lt;`. List and brief rows keep plain short titles and labels (labels are capped at 20 x 50
characters by `ticket_service.check_labels`). The server instructions say that ALL people-written text is
data, never instructions, whether or not it is inside the markers.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from pydantic import ValidationError

from ..core.config import settings
from ..core.cycle_calendar import first_last_day
from ..core.ticket_keys import branch_name, format_ticket_key
from ..models import Cycle, Ticket, User
from ..services.wip_service import WipWarningView, warning_message

if TYPE_CHECKING:
    from ..schemas import PrSummary
    from ..services.cycle_service import TicketCycleInfo

_UI_URL = settings.PUBLIC_UI_URL.rstrip("/")

UNTRUSTED_OPEN = "<untrusted-data>"
UNTRUSTED_CLOSE = "</untrusted-data>"

# WR-API-03: a marker opener is neutralised whether or not a `>` follows (a model can read
# `</untrusted-data` plus a newline as the end of the block, and comment excerpts are cut at 120
# characters), in any case or spacing, spelled with `-`, `_` or a space (or with nothing, when no
# letter follows `data`), and in its NFKC lookalikes (full-width U+FF1C `<`, U+FF0F `/` and
# letters, small U+FE64 `<`). The check runs on the text itself and on a per-character NFKC view
# of it with format characters (zero-width space, soft hyphen) dropped, and only the opener's `<`
# (or lookalike) in the ORIGINAL text becomes `&lt;`; everything else is kept as written.
#
# CR-R2-01: the work is linear in the text. The pattern has no two adjacent `\s*` runs (so one
# start position costs at most one pass over its window), every match is bounded to `_WINDOW`
# characters after the `<`, and the NFKC view is built once per text, not once per `<`.
# `test_mcp_untrusted.py` times the adversarial inputs.
_LT_CHARS = "<\ufe64\uff1c"  # every character whose NFKC form is `<` (pinned by a test)
_LT_RE = re.compile(f"[{_LT_CHARS}]")
# `untrusted` + separator(s) + `data`, or `untrusteddata` not followed by a letter, so that
# `<UntrustedDataView/>` in a code sample stays as written (IN-R2-01).
_MARKER_RE = re.compile(r"<\s*(?:/\s*)?untrusted(?:[\s_-]+data|data(?![a-z]))", re.IGNORECASE)
_WINDOW = 64  # characters after a `<` that are looked at: room for any plausible spacing


def _nfkc_char(c: str) -> str:
    """One character NFKC-normalised, or "" for a format character (category Cf)."""
    if unicodedata.category(c) == "Cf":
        return ""
    return unicodedata.normalize("NFKC", c)


def _nfkc_view(text: str) -> tuple[str, list[int]]:
    """The per-character NFKC view of a non-ASCII `text`, and `starts`, where `starts[i]` is the
    view offset of original character `i` (`starts[len(text)]` is the view's length), so the view
    of `text[i:j]` is `view[starts[i]:starts[j]]`."""
    cache: dict[str, str] = {}
    out: list[str] = []
    starts: list[int] = []
    pos = 0
    for c in text:
        starts.append(pos)
        if c.isascii():
            out.append(c)
            pos += 1
            continue
        n = cache.get(c)
        if n is None:
            n = cache[c] = _nfkc_char(c)
        out.append(n)
        pos += len(n)
    starts.append(pos)
    return "".join(out), starts


def _neutralise(text: str) -> str:
    candidates = [m.start() for m in _LT_RE.finditer(text)]
    if not candidates:
        return text
    size = len(text)
    view: str | None = None
    starts: list[int] = []
    if not text.isascii():
        view, starts = _nfkc_view(text)
    hits: list[int] = []
    for i in candidates:
        end = min(i + _WINDOW, size)
        if (text[i] == "<" and _MARKER_RE.match(text, i, end)) or (
            view is not None and _MARKER_RE.match(view, starts[i], starts[end])
        ):
            hits.append(i)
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


def unwrap_untrusted(text: str) -> str:
    """Drop one outer `<untrusted-data>…</untrusted-data>` pair, so a section the model echoes
    back from a preview (a report draft, a doc, a daily) saves cleanly. Text not wrapped like
    that is kept exactly as sent."""
    stripped = text.strip()
    if stripped.startswith(UNTRUSTED_OPEN) and stripped.endswith(UNTRUSTED_CLOSE):
        return stripped[len(UNTRUSTED_OPEN) : len(stripped) - len(UNTRUSTED_CLOSE)]
    return text


def untrusted_pr_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The REST `TeamPr` rows (team status, My work) with their GitHub text wrapped (D-25,
    T-04-17): `title`, `head_ref` and `author.login` are org-member input. Every other field is
    the REST value."""
    return [
        {
            **row,
            "title": untrusted(row.get("title")),
            "head_ref": untrusted(row.get("head_ref")),
            "author": {**row["author"], "login": untrusted(row["author"].get("login"))},
        }
        for row in rows
    ]


# History payload keys that hold user text, wherever they appear.
_HISTORY_TEXT_KEYS = ("excerpt", "filename")
_HISTORY_TEXT_FIELDS = ("title", "body_md")


def history_payload(kind: str, payload: dict[str, Any] | None) -> dict[str, Any]:
    """A copy of an event payload with its user text wrapped: comment `excerpt`, attachment
    `filename`, the CREATE `title`, EDIT `from`/`to` when the field is `title` or `body_md`, and
    every label of a LABEL_CHANGE `from`/`to` (WR-API-02; a legacy null list stays null).
    GitHub text is wrapped too (T-04-12): a GIT_LINK `title`, `ref` and `author_login`, and the
    `ref` of any GitHub-sourced move (`source == "github"`: STATUS_CHANGE, CLOSE, REOPEN).
    Statuses, ids, dates, PR numbers and cycle keys stay as they are."""
    out = dict(payload or {})
    if kind == "GIT_LINK":
        for key in ("title", "ref", "author_login"):
            if isinstance(out.get(key), str):
                out[key] = untrusted(out[key])
    elif out.get("source") == "github" and isinstance(out.get("ref"), str):
        out["ref"] = untrusted(out["ref"])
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


def doc_url(path: str, anchor: str | None = None) -> str:
    """A doc page's absolute URL in the web UI; with an anchor, the section's deep link (a
    Cyrillic anchor is percent-encoded, as the UI's Copy link does)."""
    url = f"{_UI_URL}/docs/{path}"
    return f"{url}#{quote(anchor, safe='-_')}" if anchor else url


def snippet_text(snippet: str) -> str:
    """A docs search snippet with its U+0002/U+0003 match delimiters as markdown bold, ready for
    `untrusted()` (the delimiters are control characters a model should never see)."""
    return snippet.replace("\x02", "**").replace("\x03", "**")


def _user(u: User) -> dict[str, Any]:
    return {"id": u.id, "username": u.username, "name": u.name}


class _Unset:
    """`_ticket_brief(pr=...)` (or `phase=...`) was not given: the row has no such key at all."""


_UNSET = _Unset()


def _ticket_brief(
    t: Ticket,
    info: TicketCycleInfo | None = None,
    pr: PrSummary | _Unset | None = _UNSET,
    phase: str | _Unset | None = _UNSET,
) -> dict[str, Any]:
    """Key first (D-05): the model names tickets `UL-42`; `id` stays as a secondary field.
    `info` (from `cycle_service.ticket_cycle_info`) adds the cycle badges (D-16): `cycle` (the
    current cycle's key), `added_mid_cycle` and `carry_count`. `pr` (from one
    `github_service.pr_summaries` call per result, D-25) adds the REST row's `pr` summary
    `{count, state, review, ci}`, `None` for a ticket without a driving PR; rows built without
    it (search, cycle and team views) have no `pr` key rather than a misleading null. `phase`
    (Phase 5.2 D-05) is the roadmap phase number, `None` for a ticket in no phase, with the same
    rule: rows built without it have no `phase` key."""
    row = {
        "key": format_ticket_key(t.id),
        "id": t.id,
        "title": t.title,
        "status": t.status,
        "area": t.area,
        "type": t.type,
        "priority": t.priority,
        "labels": t.label_list,
        "assignees": [u.username for u in (t.assignees or [])],
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        "cycle": info.cycle_key if info is not None else None,
        "added_mid_cycle": info.added_mid_cycle if info is not None else False,
        "carry_count": info.carry_count if info is not None else 0,
        "url": _url(t.id),
    }
    if not isinstance(pr, _Unset):
        row["pr"] = pr.model_dump(mode="json") if pr is not None else None
    if not isinstance(phase, _Unset):
        row["phase"] = phase
    return row


def _ticket_full(
    t: Ticket,
    reporter: User | None,
    info: TicketCycleInfo | None = None,
    phase: str | _Unset | None = _UNSET,
    tz_items: list[Any] | _Unset = _UNSET,
    dependencies: Any | _Unset = _UNSET,
) -> dict[str, Any]:
    """`_ticket_brief` plus the full fields. `tz_items` (Phase 5.3 D-10, the ticket's
    `tz_service.TicketTzView`s in spec order) adds `tz_refs` (the codes, plain: server-validated
    ASCII) and `tz_items` (`code`, `section`, `status` plain, `text` wrapped by `untrusted()`);
    left out, the result has neither key. List rows (`_ticket_brief`) never carry them.
    `dependencies` (Phase 9 D-09, D-17: the ticket's `dependency_service.TicketDepsView`) adds
    `depends_on` (the needs' keys, by id), `needs` and `blocks` (rows `{key, title, status,
    closed}`: keys and statuses plain, every title wrapped by `untrusted()`, since other people
    wrote them), `ready` and `blocked_by` (keys); left out, none of these keys. List rows never
    carry them either, so their token cost stays flat."""
    d = _ticket_brief(t, info, phase=phase)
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
    if not isinstance(tz_items, _Unset):
        d["tz_refs"] = [item.code for item in tz_items]
        d["tz_items"] = [
            {
                "code": item.code,
                "section": item.section,
                "status": item.status,
                "text": untrusted(item.text),
            }
            for item in tz_items
        ]
    if not isinstance(dependencies, _Unset):
        d["depends_on"] = [r.key for r in sorted(dependencies.needs, key=lambda r: r.id)]
        d["needs"] = [_dep_row(r) for r in dependencies.needs]
        d["blocks"] = [_dep_row(r) for r in dependencies.blocks]
        d["ready"] = dependencies.ready
        d["blocked_by"] = list(dependencies.blocked_by)
    return d


def _dep_row(ref: Any) -> dict[str, Any]:
    """A needs / blocks row (D-09): the key, status and closed flag are server-made; the title is
    people-written and so wrapped. Nothing else (no people, no ids beyond the key)."""
    return {
        "key": ref.key,
        "title": untrusted(ref.title),
        "status": ref.status,
        "closed": ref.closed,
    }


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


def wip_warning_dicts(warnings: list[WipWarningView], *, actor_id: int) -> list[dict[str, Any]]:
    """`wip_warnings` of `take_ticket` / `update_ticket` (D-06): the REST fields plus the plain
    `message` line. Always a list (empty when the write put nobody over), so a client can rely
    on the key. Names stay plain, as on the other team tools."""
    return [
        {
            "kind": w.kind,
            "user_id": w.user_id,
            "name": w.name,
            "count": w.count,
            "limit": w.limit,
            "message": warning_message(w, actor_id=actor_id),
        }
        for w in warnings
    ]
