from fastapi import APIRouter

from . import (
    api_tokens,
    attachments,
    auth,
    comments,
    csp_report,
    cycles,
    dashboard,
    health,
    labels,
    notifications,
    search,
    tickets,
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
router.include_router(health.router, tags=["health"])
router.include_router(csp_report.router, tags=["csp"])
