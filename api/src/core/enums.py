"""Enum-ish string constants. Stored as TEXT; validated at the Pydantic boundary."""

from __future__ import annotations

# Team areas. TRACKER = work on this tracker itself (kept separate so it can be time-boxed).
# Mirrored in ui/src/entities/Ticket/model/types.ts — keep both in sync.
AREAS = ["FRONTEND", "BACKEND", "FULLSTACK", "INFRA", "DESIGN", "QA", "DOCS", "TRACKER"]

STATUSES = ["IDEA", "BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "WONTFIX"]

PRIORITIES = ["LOW", "MEDIUM", "HIGH", "URGENT"]

TYPES = ["BUG", "FEATURE", "TASK", "IDEA"]

# View buckets (used by ?view=… on list endpoints).
#   active  — TODO/IN_PROGRESS/IN_REVIEW/BLOCKED (anything scheduled or in flight,
#             blocked included because blocked work still needs attention).
#   backlog — IDEA/BACKLOG (not scheduled yet; grooming surface).
#   archive — DONE/WONTFIX (closed).
#
# TODO sits in Active because "TODO" means scheduled-but-not-started; Backlog is
# for items that haven't been accepted into the plan. BACKLOG is distinct from
# TODO by "someone might pick this up eventually" vs "this is next".
VIEWS: dict[str, list[str]] = {
    "active": ["TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED"],
    "backlog": ["IDEA", "BACKLOG"],
    "archive": ["DONE", "WONTFIX"],
}

# Which statuses close a ticket? (Sets closed_at on transition in.)
CLOSED_STATUSES = {"DONE", "WONTFIX"}

# Weekly cycles (D-08, D-15). Stored as TEXT with CHECK constraints (migration 0009).
CYCLE_STATUSES = ["planned", "active", "closed"]
CYCLE_OUTCOMES = ["done", "wontfix", "carried", "removed"]

# Kinds of ActivityEvent
EVENT_KINDS = [
    "CREATE",
    "EDIT",
    "STATUS_CHANGE",
    "ASSIGNEE_CHANGE",
    "LABEL_CHANGE",
    "AREA_CHANGE",
    "PRIORITY_CHANGE",
    "TYPE_CHANGE",
    "COMMENT_ADD",
    "COMMENT_EDIT",
    "COMMENT_DELETE",
    "ATTACHMENT_ADD",
    "ATTACHMENT_DELETE",
    "CLOSE",
    "REOPEN",
    "WATCH",
    "UNWATCH",
    # Payload {from, to, reason}: cycle keys like "2026-W46" (or None) and why the ticket moved:
    # plan | carry_over | auto_add. Written only through ticket_service.update_ticket.
    "CYCLE_CHANGE",
    # Payload {from, to}: roadmap phase numbers like "5.2" (or None for no phase), as they were
    # when the ticket moved; a later renumber does not rewrite them. Written only through
    # ticket_service.update_ticket (Phase 5.2 D-05).
    "PHASE_CHANGE",
    # Payload {added, removed}: ТЗ codes, each list sorted by code_key. Written only through
    # ticket_service (create_ticket and update_ticket, Phase 5.3 D-10).
    "TZ_CHANGE",
    # Payload {added, removed}: ticket keys like "UL-7", each list sorted by id. Logged only on the
    # needing ticket; written only through ticket_service (create_ticket and update_ticket),
    # always with notify=False (Phase 9 D-04).
    "DEPENDENCY_CHANGE",
    # GitHub link facts (D-17), written by github_service only on a change. Payload `{change, kind
    # ("pr" | "branch"), repo, pr, ref, title, author_login, review, ci, source: "github",
    # delivery_id}` with only the relevant keys; `change` is one of linked | unlinked |
    # revert_linked | review_changed | ci_changed | linked_manually.
    "GIT_LINK",
]
