"""What a person can take next (ADR 0032): the availability rule, its order, and the suggestion
score with its reasons. Pure: no database, no clock; `next_ticket_service` loads the facts.

**Available** means all of: not started (`TODO` or `BACKLOG`; `IDEA` is not shaped work and a
started or closed ticket is not on offer), every ticket it needs is closed (DONE or WONTFIX: the
same `ready` rule as `dependency_service`, so these tools never disagree with get_ticket), nobody
holds it or the caller is among its assignees, and it sits in an open phase (numbered, not 999.x
backlog, not DONE: the roadmap's own `open` view).

**Order** of the available list: in the current cycle first, then priority (URGENT → LOW), then
phase order (`num_key`), then how many open tickets it unblocks (most first), then id.

**Suggestion score**: additive points, each with the reason that earned it, so the `why` is the
score's own explanation and never a separate story. The weights are constants here; a test pins
the order they produce, not the numbers.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from .phase_nums import is_backlog, num_key

NOT_STARTED = ("TODO", "BACKLOG")
PRIORITY_ORDER = ("URGENT", "HIGH", "MEDIUM", "LOW")

# Labels that describe the domain or the kind of work (used for affinity); size and complexity
# describe effort, not domain, so they never count as "your kind of ticket".
AFFINITY_LABEL_PREFIXES = ("spec:", "needs:")

# ── Weights ──────────────────────────────────────────────────────────────────

ASSIGNED_TO_YOU = 40
IN_CYCLE = 15
PRIORITY_POINTS = {"URGENT": 20, "HIGH": 12, "MEDIUM": 5, "LOW": 0}
PHASE_STARTED = 8
PHASE_LATE = 4  # on top of PHASE_STARTED when the phase is behind or overdue
UNBLOCKS_EACH = 2
UNBLOCKS_MAX = 10
AREA_AFFINITY = 30
LABEL_AFFINITY = 25
PHASE_AFFINITY = 15
FOLLOWS_YOUR_WORK = 20
SIBLING_PHASE = 10
SIBLING_LABEL = 10
# A history role's weight; each ticket counts once, with its strongest role.
# Tickets the caller took (done, or held and started) are the history; a linked PR they authored
# and a comment are secondary signals (the lead's call, 2026-12-02).
ROLE_WEIGHT = {"done": 3.0, "assigned": 3.0, "pr": 1.0, "commented": 0.5}
TAKEN = ("done", "assigned")
ROLE_VERB = {
    "done": "you did",
    "assigned": "you took",
    "pr": "you opened a PR for",
    "commented": "you commented on",
}
EXAMPLES = 2
# Affinity below this share of your history is noise, not a reason.
MIN_SHARE = 0.15
WHY_REASONS = 3


@dataclass(frozen=True)
class PhaseFacts:
    id: int
    num: str
    status: str
    track: str  # core/phase_track state: no_dates, upcoming, on_track, behind, overdue, done

    @property
    def open(self) -> bool:
        return not is_backlog(self.num) and self.status != "DONE"

    @property
    def started(self) -> bool:
        return self.track in ("on_track", "behind", "overdue")

    @property
    def late(self) -> bool:
        return self.track in ("behind", "overdue")


@dataclass(frozen=True)
class TicketFacts:
    """What the rules read of one ticket."""

    id: int
    status: str
    priority: str
    area: str
    labels: tuple[str, ...]
    assignee_ids: frozenset[int]
    phase_id: int | None
    in_current_cycle: bool
    open_needs: tuple[int, ...]  # ids of needs not DONE or WONTFIX
    needs: tuple[int, ...] = ()  # every need, closed ones included
    blocks_count: int = 0  # open tickets that need it


def is_available(t: TicketFacts, *, me: int, phases: dict[int, PhaseFacts]) -> bool:
    phase = phases.get(t.phase_id) if t.phase_id is not None else None
    return (
        t.status in NOT_STARTED
        and not t.open_needs
        and (not t.assignee_ids or me in t.assignee_ids)
        and phase is not None
        and phase.open
    )


def priority_rank(priority: str) -> int:
    return PRIORITY_ORDER.index(priority) if priority in PRIORITY_ORDER else len(PRIORITY_ORDER)


def available_order(t: TicketFacts, phases: dict[int, PhaseFacts]) -> tuple:
    phase = phases.get(t.phase_id) if t.phase_id is not None else None
    return (
        not t.in_current_cycle,
        priority_rank(t.priority),
        num_key(phase.num) if phase else (10**9,),
        -t.blocks_count,
        t.id,
    )


# ── History profile ──────────────────────────────────────────────────────────


@dataclass
class Profile:
    """The caller's own history, weighted: what areas, labels and phases their tickets were in.
    `total` is the summed weight; shares are against it."""

    area: Counter = field(default_factory=Counter)
    label: Counter = field(default_factory=Counter)
    phase: Counter = field(default_factory=Counter)
    tickets: Counter = field(default_factory=Counter)  # unweighted ticket count per area
    label_tickets: Counter = field(default_factory=Counter)  # unweighted ticket count per label
    total: float = 0.0
    done_ids: frozenset[int] = frozenset()
    open_ids: frozenset[int] = frozenset()  # the caller's open (started) work
    open_phase_ids: frozenset[int] = frozenset()
    open_labels: frozenset[str] = frozenset()
    roles: dict[int, str] = field(default_factory=dict)  # {past ticket id: strongest role}
    # {("area" | "label" | "phase", value): [past ticket ids]}, for naming the matches.
    members: dict[tuple[str, object], list[int]] = field(default_factory=dict)
    facts: dict[int, TicketFacts] = field(default_factory=dict)  # the past tickets' facts

    def examples(self, kind: str, value: object, like: TicketFacts | None = None) -> list[int]:
        """The past tickets to name for a match, at most `EXAMPLES`: the ones the caller took when
        there are any, else the secondary ones (a PR, a comment); among them the closest to
        `like` (one it needs, a shared spec label, the same phase, the same area), then newest."""
        ids = self.members.get((kind, value), [])
        taken = [i for i in ids if self.roles[i] in TAKEN]
        pool = taken or ids

        def closeness(i: int) -> tuple[int, int]:
            if like is None or i not in self.facts:
                return (0, -i)
            f = self.facts[i]
            spec = {x for x in f.labels if x.startswith("spec:")}
            near = (
                3 * (i in like.needs)
                + 2 * bool(spec & set(like.labels))
                + (f.phase_id is not None and f.phase_id == like.phase_id)
                + (f.area == like.area)
            )
            return (-near, -i)

        return sorted(pool, key=closeness)[:EXAMPLES]

    def share(self, counter: Counter, key: object) -> float:
        return counter[key] / self.total if self.total else 0.0


def affinity_labels(labels: tuple[str, ...] | list[str]) -> list[str]:
    return [x for x in labels if x.startswith(AFFINITY_LABEL_PREFIXES)]


def build_profile(
    history: dict[int, str],
    tickets: dict[int, TicketFacts],
    *,
    open_ids: set[int],
) -> Profile:
    """`history` is `{ticket id: strongest role}` (`done`, `assigned`, `pr`, `commented`);
    `tickets` holds the facts of those tickets; `open_ids` the caller's started, unfinished work."""
    p = Profile()
    for tid, role in history.items():
        t = tickets.get(tid)
        if t is None:
            continue
        w = ROLE_WEIGHT.get(role, 1)
        p.total += w
        p.roles[tid] = role
        p.facts[tid] = t
        p.area[t.area] += w
        p.tickets[t.area] += 1
        p.members.setdefault(("area", t.area), []).append(tid)
        for label in set(affinity_labels(t.labels)):
            p.label[label] += w
            p.label_tickets[label] += 1
            p.members.setdefault(("label", label), []).append(tid)
        if t.phase_id is not None:
            p.phase[t.phase_id] += w
            p.members.setdefault(("phase", t.phase_id), []).append(tid)
    p.done_ids = frozenset(tid for tid, role in history.items() if role == "done")
    p.open_ids = frozenset(open_ids)
    p.open_phase_ids = frozenset(
        tickets[i].phase_id for i in open_ids if i in tickets and tickets[i].phase_id is not None
    )
    p.open_labels = frozenset(
        label for i in open_ids if i in tickets for label in affinity_labels(tickets[i].labels)
    )
    return p


# ── Score ────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Reason:
    points: int
    code: str  # stable, for clients: assigned, cycle, priority, phase_started, phase_late,
    # unblocks, area, label, phase, follows, sibling_phase, sibling_label
    text: str
    matched: tuple[str, ...] = ()  # the caller's own tickets this reason rests on
    verb: str = ""  # history reasons only: "you did" …, for merging in `why`
    what: str = ""  # history reasons only: the area, label or phase matched


def _key(ticket_id: int) -> str:
    return f"UL-{ticket_id}"


def _history_reason(profile: Profile, points: int, code: str, ids: list[int], what: str) -> Reason:
    """ "you did UL-179 and UL-185 in spec:realtime": the verb of the strongest shown role."""
    roles = [profile.roles[i] for i in ids]
    if all(r == "done" for r in roles):
        verb = ROLE_VERB["done"]
    elif any(r in TAKEN for r in roles):
        verb = ROLE_VERB["assigned"]
    else:
        verb = ROLE_VERB[roles[0]]
    keys = tuple(_key(i) for i in ids)
    return Reason(points, code, f"{verb} {' and '.join(keys)} in {what}", keys, verb, what)


def score(
    t: TicketFacts,
    *,
    me: int,
    phases: dict[int, PhaseFacts],
    profile: Profile,
) -> list[Reason]:
    """Every reason this ticket fits the caller, strongest first (ties by code)."""
    out: list[Reason] = []
    phase = phases.get(t.phase_id) if t.phase_id is not None else None
    if me in t.assignee_ids:
        out.append(Reason(ASSIGNED_TO_YOU, "assigned", "already assigned to you"))
    if t.in_current_cycle:
        out.append(Reason(IN_CYCLE, "cycle", "planned for this week"))
    pts = PRIORITY_POINTS.get(t.priority, 0)
    if pts:
        out.append(Reason(pts, "priority", f"{t.priority} priority"))
    if phase is not None and phase.started:
        out.append(Reason(PHASE_STARTED, "phase_started", f"phase {phase.num} has started"))
        if phase.late:
            out.append(Reason(PHASE_LATE, "phase_late", f"phase {phase.num} is {phase.track}"))
    if t.blocks_count:
        out.append(
            Reason(
                min(UNBLOCKS_MAX, UNBLOCKS_EACH * t.blocks_count),
                "unblocks",
                f"unblocks {t.blocks_count} open ticket{'s' if t.blocks_count != 1 else ''}",
            )
        )

    if profile.total:
        area_share = profile.share(profile.area, t.area)
        if area_share >= MIN_SHARE:
            out.append(
                _history_reason(
                    profile,
                    round(AREA_AFFINITY * area_share),
                    "area",
                    profile.examples("area", t.area, t),
                    t.area,
                )
            )
        # A spec label names the domain; a needs label only when no spec label matches.
        shares = [(profile.share(profile.label, x), x) for x in affinity_labels(t.labels)]
        fits = [sx for sx in shares if sx[0] >= MIN_SHARE]
        specs = [sx for sx in fits if sx[1].startswith("spec:")]
        if fits:
            share, label = max(specs or fits)
            out.append(
                _history_reason(
                    profile,
                    round(LABEL_AFFINITY * share),
                    "label",
                    profile.examples("label", label, t),
                    label,
                )
            )
        if phase is not None:
            phase_share = profile.share(profile.phase, phase.id)
            if phase_share >= MIN_SHARE:
                out.append(
                    _history_reason(
                        profile,
                        round(PHASE_AFFINITY * phase_share),
                        "phase",
                        profile.examples("phase", phase.id, t),
                        f"phase {phase.num}",
                    )
                )

    follows = sorted(set(t.needs) & profile.done_ids)
    if follows:
        keys = tuple(_key(i) for i in follows[:3])
        out.append(
            Reason(
                FOLLOWS_YOUR_WORK,
                "follows",
                "unblocked by " + " and ".join(keys) + " that you did",
                keys,
            )
        )
    if phase is not None and phase.id in profile.open_phase_ids:
        out.append(
            Reason(SIBLING_PHASE, "sibling_phase", f"same phase as your open work ({phase.num})")
        )
    shared = sorted(set(affinity_labels(t.labels)) & profile.open_labels)
    if shared and any(x.startswith("spec:") for x in shared):
        spec = next(x for x in shared if x.startswith("spec:"))
        out.append(Reason(SIBLING_LABEL, "sibling_label", f"same {spec} as your open work"))
    return sorted(out, key=lambda r: (-r.points, r.code))


def total(reasons: list[Reason]) -> int:
    return sum(r.points for r in reasons)


def matched(reasons: list[Reason]) -> list[str]:
    """Every past ticket of the caller the reasons name, in reason order, once each."""
    return list(dict.fromkeys(k for r in reasons for k in r.matched))


def why(reasons: list[Reason]) -> str:
    """One line for a person: the strongest reasons, most important first. History reasons that
    name the same past tickets read as one ("you did UL-1 and UL-2 in FRONTEND and spec:chat")."""
    if not reasons:
        return "available now"
    parts: list[list[Reason]] = []
    for r in reasons:
        same = next((g for g in parts if r.what and g[0].what and g[0].matched == r.matched), None)
        if same is not None:
            same.append(r)
        else:
            parts.append([r])
    lines = []
    for g in parts[:WHY_REASONS]:
        if len(g) == 1:
            lines.append(g[0].text)
        else:
            lines.append(
                f"{g[0].verb} {' and '.join(g[0].matched)} in " + " and ".join(r.what for r in g)
            )
    return "; ".join(lines)
