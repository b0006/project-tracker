"""The dependency backfill's plan over many tickets and its report (Phase 9 D-11, D-13, D-14).
Pure: no I/O and no service import.

`plan_backfill` turns every body's dependency line (`core/dependency_lines`) into the links to
add. Each need the body names is checked in ticket-id order, and dropped (never guessed) as:

- `self_link`: the ticket names itself;
- `missing_target`: no ticket has that id (deleted, or never existed);
- `already_linked`: the link is stored already, so a second run adds nothing (idempotence);
- `previously_removed`: a person removed that link once (a `DEPENDENCY_CHANGE` on the ticket
  listed the key in `removed`), so a re-run never brings it back (WR-03);
- `too_many`: the ticket would need more than `MAX_DEPENDENCIES` tickets;
- `would_loop`: the link would close a loop through the stored links and the ones accepted so
  far (`find_cycle`), reported with the loop's path.

An apply that a service rule still refuses (a backstop; the CLI runs each ticket in a savepoint)
moves that ticket's links to the skipped list under the error code (`mark_failed`).

The `Разблокирует` sentences are cross-checked against the needs, informational only:
`unblocks_not_mirrored` (A says it unblocks B, B's needs do not list A), `need_not_claimed`
(B needs A, A's `Разблокирует` does not name B, not even in a range), `unblocks_missing_target`
(A claims a ticket that does not exist) and `unblocks_range` (a range, kept as text).

The CLI (`backfill-dependencies`) prints `summary_lines` and writes `render_markdown` or `to_json`
with `--report`. The source is named by file name only, never a path.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace

from .dep_graph import MAX_DEPENDENCIES, find_cycle
from .dependency_lines import KEY, Finding, parse_body

PREVIEW_LINE = "Preview only: nothing was written. Run again with --apply to write the links."

SKIP_REASONS = (
    "self_link",
    "missing_target",
    "already_linked",
    "previously_removed",
    "would_loop",
    "too_many",
)
CROSS_REASONS = (
    "unblocks_not_mirrored",
    "need_not_claimed",
    "unblocks_missing_target",
    "unblocks_range",
)


def key(ticket_id: int) -> str:
    return f"UL-{ticket_id}"


def keys(ids) -> str:
    return ", ".join(key(i) for i in ids)


@dataclass(frozen=True)
class BackfillRow:
    """One ticket: its id, status, body and the ids of the tickets it already needs."""

    id: int
    status: str
    body_md: str | None
    depends_on: tuple[int, ...] = ()


@dataclass(frozen=True)
class Skip:
    """One need of `ticket` that is not linked, and why (`path`: the loop, for `would_loop`)."""

    ticket: int
    reason: str
    target: int
    path: tuple[int, ...] = ()


@dataclass(frozen=True)
class CrossCheck:
    """One `Разблокирует` cross-check note about `ticket` (`text` for a range)."""

    ticket: int
    reason: str
    other: int | None = None
    text: str = ""


@dataclass
class BackfillPlan:
    """The links to add per ticket (ids, in the body's order), the skipped needs, the findings
    per ticket and the cross-check notes."""

    tickets_read: int = 0
    with_line: int = 0
    statuses: dict[int, str] = field(default_factory=dict)
    links: dict[int, list[int]] = field(default_factory=dict)
    # ticket id → need id → the body's item that named it, as written (the report's evidence)
    link_items: dict[int, dict[int, str]] = field(default_factory=dict)
    skipped: list[Skip] = field(default_factory=list)
    ambiguous: dict[int, list[Finding]] = field(default_factory=dict)
    info: dict[int, list[Finding]] = field(default_factory=dict)
    cross_check: list[CrossCheck] = field(default_factory=list)

    @property
    def links_count(self) -> int:
        return sum(len(v) for v in self.links.values())

    def skip_counts(self) -> Counter:
        return Counter(s.reason for s in self.skipped)

    def finding_counts(self, findings: dict[int, list[Finding]]) -> Counter:
        return Counter(f.reason for fs in findings.values() for f in fs)

    def cross_counts(self) -> Counter:
        return Counter(c.reason for c in self.cross_check)


def plural(n: int, word: str, words: str | None = None) -> str:
    """`1 ticket`, `2 tickets`."""
    return f"{n} {word if n == 1 else (words or word + 's')}"


def _range_bounds(text: str) -> tuple[int, int]:
    a, b = (int(m.group(1)) for m in KEY.finditer(text))
    return min(a, b), max(a, b)


def plan_backfill(
    rows: list[BackfillRow],
    existing: dict[int, list[int]],
    removed: dict[int, set[int]] | None = None,
) -> BackfillPlan:
    """The plan over `rows` (every ticket), given the stored links `existing` (ticket id → the
    ids it needs) and the links people removed once, `removed` (ticket id → ids; never added
    again). A row's own `depends_on` counts as stored too."""
    removed = removed or {}
    ordered = sorted(rows, key=lambda r: r.id)
    ids = {r.id for r in ordered}
    plan = BackfillPlan(tickets_read=len(ordered), statuses={r.id: r.status for r in ordered})
    working: dict[int, list[int]] = {t: list(v) for t, v in existing.items()}
    for row in ordered:
        for dep in row.depends_on:
            if dep not in working.setdefault(row.id, []):
                working[row.id].append(dep)
    stated: dict[int, list[int]] = {}  # each ticket's needs that name another real ticket
    claims: dict[int, list[int]] = {}
    ranges: dict[int, list[str]] = {}
    for row in ordered:
        parsed = parse_body(row.body_md)
        if not any(f.reason == "no_dependency_line" for f in parsed.info):
            plan.with_line += 1
        if parsed.ambiguous:
            plan.ambiguous[row.id] = list(parsed.ambiguous)
        if parsed.info:
            plan.info[row.id] = list(parsed.info)
        claims[row.id] = parsed.unblocks
        ranges[row.id] = parsed.unblock_ranges
        stored = set(working.get(row.id, ()))
        adds: list[int] = []
        for dep in parsed.needs:
            if dep == row.id:
                plan.skipped.append(Skip(row.id, "self_link", dep))
                continue
            if dep not in ids:
                plan.skipped.append(Skip(row.id, "missing_target", dep))
                continue
            stated.setdefault(row.id, []).append(dep)
            if dep in stored:
                plan.skipped.append(Skip(row.id, "already_linked", dep))
                continue
            if dep in removed.get(row.id, ()):
                plan.skipped.append(Skip(row.id, "previously_removed", dep))
                continue
            mine = working.setdefault(row.id, [])
            if len(mine) >= MAX_DEPENDENCIES:
                plan.skipped.append(Skip(row.id, "too_many", dep))
                continue
            mine.append(dep)
            loop = find_cycle(working, row.id)
            if loop is not None:
                mine.pop()
                plan.skipped.append(Skip(row.id, "would_loop", dep, tuple(loop)))
                continue
            adds.append(dep)
        if adds:
            plan.links[row.id] = adds
            plan.link_items[row.id] = {d: parsed.need_items.get(d, key(d)) for d in adds}
    plan.cross_check = _cross_check(ordered, ids, stated, claims, ranges)
    return plan


def _cross_check(
    ordered: list[BackfillRow],
    ids: set[int],
    stated: dict[int, list[int]],
    claims: dict[int, list[int]],
    ranges: dict[int, list[str]],
) -> list[CrossCheck]:
    out: list[CrossCheck] = []
    for row in ordered:
        for other in claims.get(row.id, ()):
            if other not in ids:
                out.append(CrossCheck(row.id, "unblocks_missing_target", other))
            elif row.id not in stated.get(other, ()):
                out.append(CrossCheck(row.id, "unblocks_not_mirrored", other))
        for text in ranges.get(row.id, ()):
            out.append(CrossCheck(row.id, "unblocks_range", None, text))
    for row in ordered:
        for dep in sorted(stated.get(row.id, ())):
            covered = row.id in claims.get(dep, ()) or any(
                lo <= row.id <= hi for lo, hi in map(_range_bounds, ranges.get(dep, ()))
            )
            if not covered:
                out.append(CrossCheck(row.id, "need_not_claimed", dep))
    return out


def mark_failed(plan: BackfillPlan, ticket_id: int, code: str) -> BackfillPlan:
    """The plan with `ticket_id`'s links moved to the skipped list under `code` (an apply the
    service refused; nothing of that ticket was written)."""
    links = dict(plan.links)
    failed = links.pop(ticket_id, [])
    return replace(
        plan,
        links=links,
        skipped=[*plan.skipped, *(Skip(ticket_id, code, dep) for dep in failed)],
    )


def _counts_text(counts: Counter, reasons) -> str:
    named = [f"{counts.get(r, 0)} {r}" for r in reasons]
    named += [f"{n} {r}" for r, n in sorted(counts.items()) if r not in reasons]
    return ", ".join(named)


def _all_counts_text(counts: Counter) -> str:
    return ", ".join(f"{n} {r}" for r, n in sorted(counts.items())) or "none"


def count_lines(plan: BackfillPlan, *, applied: bool) -> list[str]:
    """The counts, one line each (the summary's body, shared by the printout and the report)."""
    verb = "added" if applied else "to add"
    amb = plan.finding_counts(plan.ambiguous)
    return [
        f"tickets: {plan.tickets_read} read, {plan.with_line} with a dependency line",
        f"links: {plan.links_count} {verb} on {plural(len(plan.links), 'ticket')}",
        f"skipped: {_counts_text(plan.skip_counts(), SKIP_REASONS)}",
        f"ambiguous (not linked): {plural(sum(amb.values()), 'finding')} on "
        f"{plural(len(plan.ambiguous), 'ticket')} ({_all_counts_text(amb)})",
        f"info: {_all_counts_text(plan.finding_counts(plan.info))}",
        f"Разблокирует cross-check (informational): "
        f"{_counts_text(plan.cross_counts(), CROSS_REASONS)}",
    ]


def summary_lines(plan: BackfillPlan, *, source: str, applied: bool, actor: str) -> list[str]:
    """The command's printed summary, in the style of the import commands."""
    mode = "applied" if applied else "preview"
    lines = [
        f"backfill-dependencies ({mode}, source {source}, as {actor}):",
        *(f"  {line}" for line in count_lines(plan, applied=applied)),
    ]
    if not applied:
        lines.append(PREVIEW_LINE)
    return lines


def _cell(text: str) -> str:
    """Plain text for one Markdown table cell: one line, pipes escaped."""
    return " ".join(text.split()).replace("|", "\\|") or "—"


HOW_TO_APPLY = (
    "Only after the lead's yes (D-11): run the same command against the production database "
    "inside the api container with `--as <lead>` to preview it there, then add `--apply`. It "
    "writes through the ticket service with notifications off (no bell, no Telegram), never "
    "removes a link and never edits a body. A second run adds nothing, and it never brings back "
    "a link someone removed (`previously_removed`)."
)


def render_markdown(plan: BackfillPlan, *, source: str, applied: bool, actor: str) -> str:
    """The full report as Markdown: Summary, Will link, Skipped, Ambiguous (not linked), Info,
    the Разблокирует cross-check and How to apply."""
    mode = "applied" if applied else "preview, nothing was written"
    out = [
        "# Dependency backfill report",
        "",
        f"Source: `{source}`. Mode: {mode}. Credited to: {actor}.",
        "",
        "## Summary",
        "",
        *(f"- {line}" for line in count_lines(plan, applied=applied)),
        "",
        "## Will link" if not applied else "## Linked",
        "",
    ]
    if plan.links:
        out += [
            "| Ticket | Status | Needs (links to add) | As written (each item, its note included) |",
            "|---|---|---|---|",
        ]
        for t in sorted(plan.links):
            out.append(
                f"| {key(t)} | {plan.statuses.get(t, '')} | {keys(plan.links[t])} | "
                f"{_cell(' · '.join(_items(plan, t)))} |"
            )
    else:
        out.append("Nothing to link.")
    out += ["", "## Skipped", ""]
    if plan.skipped:
        out += ["| Reason | Ticket | Key | Loop path |", "|---|---|---|---|"]
        for s in sorted(plan.skipped, key=lambda s: (s.reason, s.ticket, s.target)):
            path = " → ".join(key(i) for i in s.path) or "—"
            out.append(f"| {s.reason} | {key(s.ticket)} | {key(s.target)} | {path} |")
    else:
        out.append("Nothing skipped.")
    out += _findings_section("Ambiguous (not linked)", plan.ambiguous, "Suggested keys")
    out += _findings_section("Info", plan.info, "Keys")
    out += ["", "## Разблокирует cross-check (informational)", ""]
    out.append(
        "Never an error and never a link: the `Разблокирует` sentences disagree with the needs "
        "often. Counts: " + _counts_text(plan.cross_counts(), CROSS_REASONS) + "."
    )
    labels = {
        "unblocks_missing_target": "Claims a ticket that does not exist",
        "unblocks_range": "Ranges (kept as text, never expanded)",
        "unblocks_not_mirrored": "Claims with no matching need (the other ticket does not need it)",
        "need_not_claimed": "Needs not mirrored (the needed ticket's Разблокирует does not name it)",
    }
    for reason in CROSS_REASONS:
        notes = [c for c in plan.cross_check if c.reason == reason]
        out += ["", f"### {labels[reason]} ({len(notes)})", ""]
        if not notes:
            out.append("None.")
        for c in notes:
            if reason == "unblocks_range":
                out.append(f"- {key(c.ticket)}: {_cell(c.text)}")
            elif reason == "need_not_claimed":
                out.append(f"- {key(c.ticket)} needs {key(c.other)}")
            else:
                out.append(f"- {key(c.ticket)} unblocks {key(c.other)}")
    out += ["", "## How to apply", "", HOW_TO_APPLY, ""]
    return "\n".join(out)


def _items(plan: BackfillPlan, ticket: int) -> list[str]:
    """The distinct body items behind `ticket`'s links, in link order (`UL-4 и UL-5 (готовы)`
    stands once for both of its keys)."""
    found = plan.link_items.get(ticket, {})
    return list(dict.fromkeys(found.get(d, key(d)) for d in plan.links.get(ticket, ())))


def _findings_section(title: str, findings: dict[int, list[Finding]], keys_label: str) -> list[str]:
    out = ["", f"## {title}", ""]
    rows = [(f.reason, t, f) for t, fs in findings.items() for f in fs]
    if not rows:
        return [*out, "None."]
    out += [f"| Reason | Ticket | {keys_label} | Excerpt |", "|---|---|---|---|"]
    for reason, t, f in sorted(rows, key=lambda r: (r[0], r[1])):
        out.append(f"| {reason} | {key(t)} | {keys(f.keys) or '—'} | {_cell(f.text)} |")
    return out


def to_json(plan: BackfillPlan, *, source: str, applied: bool, actor: str) -> dict:
    """The same content as `render_markdown`, as a JSON-ready dict (keys as `UL-n`)."""

    def findings(by_ticket: dict[int, list[Finding]]) -> list[dict]:
        return [
            {"reason": f.reason, "ticket": key(t), "keys": [key(k) for k in f.keys], "text": f.text}
            for t in sorted(by_ticket)
            for f in by_ticket[t]
        ]

    return {
        "source": source,
        "applied": applied,
        "actor": actor,
        "summary": count_lines(plan, applied=applied),
        "counts": {
            "tickets_read": plan.tickets_read,
            "with_line": plan.with_line,
            "links": plan.links_count,
            "tickets_linked": len(plan.links),
            "skipped": dict(plan.skip_counts()),
            "ambiguous": dict(plan.finding_counts(plan.ambiguous)),
            "info": dict(plan.finding_counts(plan.info)),
            "cross_check": dict(plan.cross_counts()),
        },
        "will_link": [
            {
                "ticket": key(t),
                "status": plan.statuses.get(t, ""),
                "needs": [key(k) for k in v],
                "as_written": _items(plan, t),
            }
            for t, v in sorted(plan.links.items())
        ],
        "skipped": [
            {
                "reason": s.reason,
                "ticket": key(s.ticket),
                "key": key(s.target),
                "path": [key(i) for i in s.path],
            }
            for s in plan.skipped
        ],
        "ambiguous": findings(plan.ambiguous),
        "info": findings(plan.info),
        "cross_check": [
            {
                "reason": c.reason,
                "ticket": key(c.ticket),
                "other": key(c.other) if c.other is not None else None,
                "text": c.text,
            }
            for c in plan.cross_check
        ],
        "how_to_apply": HOW_TO_APPLY,
    }
