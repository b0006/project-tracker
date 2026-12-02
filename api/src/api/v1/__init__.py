from fastapi import APIRouter

from . import (
    api_tokens,
    attachments,
    auth,
    calendar_feed,
    comments,
    csp_report,
    cycles,
    daily,
    dashboard,
    docs,
    github,
    github_webhook,
    health,
    labels,
    meetings,
    meta,
    next_tickets,
    notifications,
    reports,
    roadmap,
    search,
    team,
    telegram,
    tickets,
    tz,
    users,
)

router = APIRouter()
router.include_router(auth.router, prefix="/auth", tags=["auth"])
router.include_router(api_tokens.router, prefix="/auth/api-tokens", tags=["api-tokens"])
router.include_router(users.router, prefix="/users", tags=["users"])
router.include_router(tickets.router, prefix="/tickets", tags=["tickets"])
router.include_router(comments.router, tags=["comments"])  # paths are already nested
router.include_router(attachments.router, prefix="/attachments", tags=["attachments"])
router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
router.include_router(search.router, prefix="/search", tags=["search"])
router.include_router(labels.router, prefix="/labels", tags=["labels"])
# No prefix: the paths carry /cycles, and /tickets/{ticket_ref}/take lands here in plan 02-04.
router.include_router(cycles.router, tags=["cycles"])
# No prefix: /reports/me and /reports/{report_id}/… (int ids, so /reports/team stays free).
router.include_router(reports.router, tags=["reports"])
# No prefix: /team/status, /me/work and /specs/progress (one read model, D-13).
router.include_router(team.router, tags=["team"])
# No prefix: /me/available-tickets and /me/next-tickets (ADR 0032, what can I take next).
router.include_router(next_tickets.router, tags=["team"])
# No prefix: /tickets/{ticket_ref}/development and, later, the /github/* lead routes (D-25).
router.include_router(github.router, tags=["github"])
# /docs/tree and /docs/pages/by-path/{path:path} (Phase 5). Later sub-resources use
# /docs/pages/{page_id:int}/…, so the by-path splat never swallows them (RESEARCH Pitfall 4).
router.include_router(docs.router, prefix="/docs", tags=["docs"])
# The caller's own Telegram link (Phase 6, D-24): /telegram/me, /telegram/link, /telegram/notify.
router.include_router(telegram.router, prefix="/telegram", tags=["telegram"])
# No prefix: the paths carry /roadmap and /phases (Phase 5.2); dotted numbers such as /phases/5.2
# route because {num} is a str segment.
router.include_router(roadmap.router, tags=["roadmap"])
# No prefix: /daily, /daily/me and /daily/history (Phase 5.4, D-12).
router.include_router(daily.router, tags=["daily"])
# No prefix: the paths carry /tz and /tz/items (Phase 5.3, ТЗ coverage).
router.include_router(tz.router, tags=["tz"])
# No prefix: the paths carry /meetings (Phase 7, D-16); later plans add /meetings/prefs before the
# id routes.
router.include_router(meetings.router, tags=["meetings"])
# The caller's own calendar subscription (Phase 7, D-26): /calendar/feed.
router.include_router(calendar_feed.router, tags=["meetings"])
# Public, no session and no DB: the zone list the /group12 page reads before sign-in (Phase 7, A14).
router.include_router(meta.router, prefix="/meta", tags=["meta"])
router.include_router(health.router, tags=["health"])
router.include_router(csp_report.router, tags=["csp"])
# Public, HMAC-verified GitHub receiver (D-08); hidden from the schema like csp-report.
router.include_router(github_webhook.router, tags=["github"])
# Public, the token in the path: calendar apps fetch /calendar/{token}.ics with no session (D-27);
# hidden from the schema.
router.include_router(calendar_feed.public_router)
