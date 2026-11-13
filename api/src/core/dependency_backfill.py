"""The dependency backfill's plan over many tickets and its report (Phase 9 D-11, D-13, D-14).
Pure: no I/O and no service import.

`plan_backfill` turns every body's dependency line (`core/dependency_lines`) into the links to
add, minus the links already stored. The CLI (`backfill-dependencies`) prints `summary_lines`;
it applies the plan only with `--apply`, through `ticket_service.update_ticket(...,
notify=False)`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .dependency_lines import Finding, parse_body

PREVIEW_LINE = "Preview only: nothing was written. Run again with --apply to write the links."


@dataclass(frozen=True)
class BackfillRow:
    """One ticket: its id, status, body and the ids of the tickets it already needs."""

    id: int
    status: str
    body_md: str | None
    depends_on: tuple[int, ...] = ()


@dataclass
class BackfillPlan:
    """The links to add per ticket (ids, in the body's order) and every finding per ticket."""

    tickets_read: int = 0
    with_line: int = 0
    links: dict[int, list[int]] = field(default_factory=dict)
    ambiguous: dict[int, list[Finding]] = field(default_factory=dict)
    info: dict[int, list[Finding]] = field(default_factory=dict)

    @property
    def links_count(self) -> int:
        return sum(len(v) for v in self.links.values())


def plural(n: int, word: str, words: str | None = None) -> str:
    """`1 ticket`, `2 tickets`."""
    return f"{n} {word if n == 1 else (words or word + 's')}"


def plan_backfill(rows: list[BackfillRow], existing: dict[int, list[int]]) -> BackfillPlan:
    """The plan over `rows` (every ticket), given the stored links `existing`."""
    plan = BackfillPlan(tickets_read=len(rows))
    for row in sorted(rows, key=lambda r: r.id):
        parsed = parse_body(row.body_md)
        if not any(f.reason == "no_dependency_line" for f in parsed.info):
            plan.with_line += 1
        if parsed.ambiguous:
            plan.ambiguous[row.id] = list(parsed.ambiguous)
        if parsed.info:
            plan.info[row.id] = list(parsed.info)
        stored = {*existing.get(row.id, ()), *row.depends_on}
        adds = [k for k in parsed.needs if k not in stored]
        if adds:
            plan.links[row.id] = adds
    return plan


def summary_lines(plan: BackfillPlan, *, source: str, applied: bool, actor: str) -> list[str]:
    """The command's printed summary, in the style of the import commands."""
    mode = "applied" if applied else "preview"
    verb = "added" if applied else "to add"
    lines = [
        f"backfill-dependencies ({mode}, source {source}, as {actor}):",
        f"  tickets: {plan.tickets_read} read, {plan.with_line} with a dependency line",
        f"  links: {plan.links_count} {verb} on {plural(len(plan.links), 'ticket')}",
        f"  ambiguous (not linked): {plural(sum(map(len, plan.ambiguous.values())), 'finding')} "
        f"on {plural(len(plan.ambiguous), 'ticket')}",
    ]
    if not applied:
        lines.append(PREVIEW_LINE)
    return lines
