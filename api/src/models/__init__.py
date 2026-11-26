"""Models are imported here so Alembic picks them all up via Base.metadata."""

from .api_token import ApiToken
from .attachment import Attachment
from .auth_link import AuthLink
from .base import Base
from .comment import Comment
from .cycle import Cycle, CycleTicket
from .daily import DailyPost, DailyPostTicket
from .db_schema import DbSchemaState
from .doc import DocComment, DocPage, DocPageVersion, DocSection
from .event import ActivityEvent
from .github import GithubDelivery, GithubPullRequest, GithubUnmappedAccount, TicketGitLink
from .meeting import (
    CalendarFeed,
    Meeting,
    MeetingAttendee,
    MeetingChange,
    MeetingException,
    MeetingNotice,
    MeetingNotifyCursor,
    MeetingOccurrenceNote,
    MeetingRsvp,
)
from .notification import Notification
from .outbound_email import OutboundEmail
from .report import WeeklyReport, WeeklyReportSubmission
from .revoked_refresh_token import RevokedRefreshToken
from .roadmap import Phase, PhaseImport, PhaseLink, TicketImport
from .scheduled_run import ScheduledRun
from .team_settings import TeamSettings, TeamSettingsChange, TeamSettingsOverride
from .telegram import (
    OutboundTelegram,
    TelegramDestination,
    TelegramLinkToken,
    TelegramState,
    TelegramSubscription,
)
from .ticket import Ticket, TicketAssignee
from .ticket_key_watermark import TicketKeyWatermark
from .ticket_link import TicketLink
from .tz import TicketTzLink, TzItem, TzLinkImport
from .user import User
from .watcher import Watcher

__all__ = [
    "ActivityEvent",
    "ApiToken",
    "Attachment",
    "AuthLink",
    "Base",
    "CalendarFeed",
    "Comment",
    "Cycle",
    "CycleTicket",
    "DailyPost",
    "DailyPostTicket",
    "DbSchemaState",
    "DocComment",
    "DocPage",
    "DocPageVersion",
    "DocSection",
    "GithubDelivery",
    "GithubPullRequest",
    "GithubUnmappedAccount",
    "Meeting",
    "MeetingAttendee",
    "MeetingChange",
    "MeetingException",
    "MeetingNotice",
    "MeetingNotifyCursor",
    "MeetingOccurrenceNote",
    "MeetingRsvp",
    "Notification",
    "OutboundEmail",
    "OutboundTelegram",
    "Phase",
    "PhaseImport",
    "PhaseLink",
    "RevokedRefreshToken",
    "ScheduledRun",
    "TeamSettings",
    "TeamSettingsChange",
    "TeamSettingsOverride",
    "TelegramDestination",
    "TelegramLinkToken",
    "TelegramState",
    "TelegramSubscription",
    "Ticket",
    "TicketAssignee",
    "TicketGitLink",
    "TicketImport",
    "TicketKeyWatermark",
    "TicketLink",
    "TicketTzLink",
    "TzItem",
    "TzLinkImport",
    "User",
    "Watcher",
    "WeeklyReport",
    "WeeklyReportSubmission",
]
