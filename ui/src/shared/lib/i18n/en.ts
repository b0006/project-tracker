/**
 * English is the source dictionary: its keys define `TranslationKey`, and `ru` must cover
 * every one of them. Keys are flat (dot-separated) so `t()` stays a trivial lookup.
 */
export const en = {
  'header.search': 'Search',
  'header.searchTickets': 'Search tickets',
  'header.settings': 'Settings',
  'header.logOut': 'Log out',
  'header.openNavigation': 'Open navigation',
  'header.accountMenu': 'Account menu for {name}',
  'nav.label': 'Navigation',
  'nav.close': 'Close navigation',
  'nav.myWork': 'My work',
  'nav.team': 'Team',
  'nav.daily': 'Daily',
  'nav.meetings': 'Meetings',
  'nav.report': 'Report',
  'nav.board': 'Board',
  'nav.cycles': 'Cycles',
  'nav.active': 'Active',
  'nav.myBacklog': 'My Backlog',
  'nav.backlog': 'Backlog',
  'nav.archive': 'Archive',
  'nav.roadmap': 'Roadmap',
  'nav.tz': 'ТЗ',
  'nav.docs': 'Docs',
  'nav.users': 'Users',
  'nav.github': 'GitHub',
  'nav.settings': 'Settings',

  // --- Notifications: the shared describeEvent summaries and the bell drawer ---------------------

  // Fallback words for kinds without their own sentence (describeEvent's KIND_LABEL).
  'notifications.kind.created': 'created',
  'notifications.kind.edited': 'edited',
  'notifications.kind.statusChange': 'status change',
  'notifications.kind.reassigned': 'reassigned',
  'notifications.kind.commented': 'commented',
  'notifications.kind.attached': 'attached',
  'notifications.kind.closed': 'closed',
  'notifications.kind.reopened': 'reopened',
  'notifications.kind.cycleChange': 'cycle change',
  'notifications.kind.githubUpdate': 'GitHub update',
  'notifications.kind.phaseChange': 'phase change',
  'notifications.kind.tzLinks': 'ТЗ links',
  'notifications.kind.dependencies': 'dependencies',
  'notifications.actorTracker': 'Tracker',

  // Cycle change (describeEvent).
  'notifications.cycleAdded': 'added it to {to}',
  'notifications.cycleRemoved': 'removed it from {from}',
  'notifications.cycleAddedInProgress': 'added it to {to} on moving to IN_PROGRESS',
  'notifications.cycleCarriedOver': 'carried it over from {from} to {to}',
  'notifications.cycleArrow': 'cycle {from} → {to}',

  // Phase change (describeEvent).
  'notifications.phaseMovedTo': 'moved it to phase {to}',
  'notifications.phaseMovedBetween': 'moved it from phase {from} to phase {to}',
  'notifications.phaseRemovedFrom': 'removed it from phase {from}',
  'notifications.phaseArrow': 'phase {from} → {to}',

  // Shared list words (describeEvent).
  'notifications.andMore': '{list} and {count} more',
  'notifications.linked': 'linked {list}',
  'notifications.unlinked': 'unlinked {list}',
  'notifications.and': ' and ',
  'notifications.addedToNeeds': 'added {list} to Needs',
  'notifications.removedFromNeeds': 'removed {list} from Needs',
  'notifications.removed': 'removed {list}',

  // GitHub-driven move suffixes and review/CI words (describeEvent).
  'notifications.fromPr': ' · from PR #{pr}',
  'notifications.fromBranch': ' · from branch {ref}',
  'notifications.review.approved': 'approved',
  'notifications.review.changesRequested': 'changes requested',
  'notifications.review.reviewNeeded': 'review needed',
  'notifications.ci.failing': 'CI failing',
  'notifications.ci.passed': 'CI passed',
  'notifications.ci.running': 'CI running',
  'notifications.branch': 'branch {ref}',
  'notifications.prRef': 'PR #{pr}',
  'notifications.linkedRevert': "linked revert {subject} (it doesn't move the ticket)",
  'notifications.linkedByHand': 'linked PR #{pr} by hand',
  'notifications.prReviewRequested': 'PR #{pr}: review requested',
  'notifications.prReviewWord': 'PR #{pr}: {word}',
  'notifications.prCiWord': 'PR #{pr}: {word}',

  // The remaining summary sentences (describeEvent).
  'notifications.createdTitle': 'created: {title}',
  'notifications.createdTicket': 'created the ticket',
  'notifications.editedField': 'edited {field}',
  'notifications.statusArrow': 'status {from} → {to}',
  'notifications.assigneeChanged': 'assignee changed',
  'notifications.areaArrow': 'area {from} → {to}',
  'notifications.priorityArrow': 'priority {from} → {to}',
  'notifications.typeArrow': 'type {from} → {to}',
  'notifications.labelsUpdated': 'labels updated',
  'notifications.commentedExcerpt': 'commented: "{excerpt}"',
  'notifications.editedComment': 'edited a comment',
  'notifications.deletedComment': 'deleted a comment',
  'notifications.attachedFile': 'attached {file}',
  'notifications.removedFile': 'removed {file}',
  'notifications.attachment': 'attachment',

  // Bell drawer chrome.
  'notifications.title': 'Notifications',
  'notifications.bellLabel': 'Notifications',
  'notifications.markAllRead': 'Mark all read',
  'notifications.allCaughtUp': "You're all caught up.",
  'notifications.mentionedYou': 'mentioned you',
  'notifications.blockedOnYou': 'Blocked on you',
  'notifications.reviewRequested': 'Review requested',
  'notifications.reportReminder': 'Your weekly report draft is ready — review and submit it.',
  'notifications.dailyReminder': "Post your daily — it's past the due time.",
  'notifications.memberGone': 'A new member registered themselves',
  'notifications.memberJoined': '(@{username}) registered themselves',
  'notifications.memberJoinedWithLogin': '(@{username}, GitHub @{login}) registered themselves',
  'notifications.reportTag': 'Report',
  'notifications.dailyTag': 'Daily',
  'notifications.newMemberTag': 'New member',
  'notifications.meetingTag': 'Meeting',
  'notifications.meetingReminderTag': 'Reminder',
  'notifications.meetingNoticeFallback': 'A meeting notice.',
  'notifications.join': 'Join',
  'notifications.opensNewTab': '(opens in a new tab)',

  // Meeting notice sentences (the bell drawer).
  'notifications.meeting.noLongerInvited': "You're no longer invited to {title}.",
  'notifications.meeting.createdWeekly':
    'New meeting: {title}, every {weekday} at {clock}, first on {date}.',
  'notifications.meeting.createdBiweekly':
    'New meeting: {title}, every 2 weeks on {weekday} at {clock}, first on {date}.',
  'notifications.meeting.createdOnce': 'New meeting: {title}, {date} {clock}.',
  'notifications.meeting.retimed': '{title} now starts at {weekday} {clock}, from {date}.',
  'notifications.meeting.backOn': '{title} is back on, {date} {clock}.',
  'notifications.meeting.moved': '{title} on {from} moved to {date} {clock}.',
  'notifications.meeting.cancelled': '{title} is cancelled.',
  'notifications.meeting.off': '{title} on {day} is off.',
  'notifications.meeting.in15': '{title} in 15 minutes.',
  'notifications.meeting.whenToday': 'today at',
  'notifications.meeting.whenTomorrow': 'tomorrow at',
  'notifications.meeting.whenOn': 'on {date} at',
  'notifications.meeting.whenAt': '{title} {when} {clock}',
  'notifications.meeting.rsvp': "{name} can't make {title} on {day}.",
  'notifications.meeting.someone': 'Someone',
  'notifications.meeting.yourTime': ' (your time)',

  // --- My work page -----------------------------------------------------------------------------
  'myWork.title': 'My work',
  'myWork.newTicket': 'New ticket',
  'myWork.updatesTitle': 'Updates on tickets I watch',
  'myWork.noUpdates': 'No updates on tickets you watch.',
  'myWork.updatesLoadError': "Couldn't load the updates.",
  'myWork.cycleProgress': 'Cycle progress',
  'myWork.wipOverLimit':
    'You have {count} {tickets} in progress (limit {limit}). Finish one before taking another.',

  // This week panel.
  'myWork.thisWeek': 'This week',
  'myWork.group.inProgress': 'In progress',
  'myWork.group.inReview': 'In review',
  'myWork.group.blocked': 'Blocked',
  'myWork.group.toDo': 'To do',
  'myWork.group.backlog': 'Backlog',
  'myWork.group.doneThisWeek': 'Done this week',
  'myWork.workLoadError': "Couldn't load your work.",
  'myWork.workLoadErrorDesc': 'Check your connection and try again.',
  'myWork.reloadWork': 'Reload my work',
  'myWork.cycleEmptyTitle': "Nothing of yours in this week's cycle",
  'myWork.cycleEmptyDesc':
    'Take a ticket from Unassigned in this cycle, or move one of yours to IN_PROGRESS and it joins the week on its own.',
  'myWork.openThisWeek': 'Open this week',

  // Report status card.
  'myWork.myReport': 'My report',
  'myWork.reportLoadError': "Couldn't load your report status.",
  'myWork.reloadReport': 'Reload report status',

  // Reviews requested panel.
  'myWork.reviewsRequested': 'Reviews requested',
  'myWork.noReviews': 'No reviews requested from you.',
  'myWork.reviewsNeedHandle': 'Review requests show up here once your lead adds your GitHub handle.',
  'myWork.requestedDay': 'requested {day}',

  // Upcoming meetings card.
  'myWork.upcomingMeetings': 'Upcoming meetings',
  'myWork.allMeetings': 'All meetings',
  'myWork.meetingsLoadError': "Couldn't load your meetings.",
  'myWork.reloadMeetings': 'Reload meetings',
  'myWork.now': 'Now',
  'myWork.yourTime': ' (your time)',

  // Waiting on you panel.
  'myWork.waitingOnYou': 'Waiting on you',
  'myWork.nothingWaiting': 'Nothing is waiting on you.',
  'myWork.markMentionRead': 'Mark the mention on {key} as read',
  'myWork.markAsRead': 'Mark as read',
  'myWork.markReadError': "Couldn't mark it as read. Try again.",
  'myWork.mentionedYouBy': '{name} mentioned you · {day}',
  'myWork.someone': 'Someone',

  // Your daily card.
  'myWork.yourDaily': 'Your daily',
  'myWork.dailyLoadError': "Couldn't load your daily.",
  'myWork.reloadDaily': 'Reload your daily',
  'myWork.dailyNotPosted': "You haven't posted today's daily.",
  'myWork.dailyDue': 'Due {due}.',
  'myWork.dailyNotPostedDue': 'Not posted yet · due {due}',
  'myWork.postDaily': "Post today's daily",
  'myWork.posted': 'Posted {time}',
  'myWork.editDaily': 'Edit on the Daily page',
} as const

export type TranslationKey = keyof typeof en
