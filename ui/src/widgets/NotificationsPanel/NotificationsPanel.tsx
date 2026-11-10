import { Button, Drawer, Empty, Flex, Spin, Tag, Typography, theme } from 'antd'
import {
  CalendarOutlined,
  CarryOutOutlined,
  CheckOutlined,
  ClockCircleOutlined,
  EyeOutlined,
  FileTextOutlined,
  UserAddOutlined,
  VideoCameraOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import { useId, type ReactNode } from 'react'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { useMinuteClock } from '@/entities/Daily'
import {
  dayKeyOf,
  formatDayKey,
  formatMeetingDate,
  formatMeetingTime,
  isDayKey,
  isSafeCallUrl,
  shiftDayKey,
} from '@/entities/Meeting'
import {
  describeEvent,
  MEETING_REASONS,
  useListNotificationsQuery,
  useMarkAllReadMutation,
  useMarkReadMutation,
  type ActivityEvent,
  type Notification,
  type NotificationMeetingPayload,
  type NotificationOccurrence,
  type NotificationReason,
  type NotificationSubjectUser,
} from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { selectUser } from '@/entities/User'
import {
  getRouteDaily,
  getRouteMeetings,
  getRouteReport,
  getRouteTicket,
  getRouteUsers,
} from '@/shared/const/router'
import { formatClock, browserZone } from '@/shared/lib/timeZone'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Text } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

const keyOf = (event: ActivityEvent) => event.ticket_key || formatTicketKey(event.ticket_id)

// D-06 (UI-SPEC U27), verbatim.
const REMINDER_TEXT = 'Your weekly report draft is ready — review and submit it.'
// D-16 (UI-SPEC U32), verbatim: the due time is an env value the notice carries no payload for.
const DAILY_REMINDER_TEXT = "Post your daily — it's past the due time."

// An event-less notice opens the server's in-app link only when it is exactly the report, with an
// optional cycle key (`/report`, `/report?cycle=current|previous|2026-W46`). Anything else, such as
// `/report/team` (lead-only) or a dot-segment path like `/report/../users`, falls back to `/report`
// (ui2 IN-02).
const REPORT_LINK = /^\/report(?:\?cycle=(?:current|previous|\d{4}-W\d{2}))?$/
const reportLinkOf = (n: Notification) =>
  typeof n.link === 'string' && REPORT_LINK.test(n.link) ? n.link : getRouteReport()

// A `member_joined` notice opens the new member's row on the Users page only when the link is
// exactly `/users?user=<id>`; anything else opens `/users` (Interaction Contract 10).
const USERS_LINK = /^\/users\?user=\d+$/
const usersLinkOf = (n: Notification) =>
  typeof n.link === 'string' && USERS_LINK.test(n.link) ? n.link : getRouteUsers()

// D-32, verbatim. A member with no GitHub login drops ", GitHub @…" so the row never shows "@null"
// (Interaction Contract 10). The values are people-written: they only ever reach React text.
const SUBJECT_GONE_TEXT = 'A new member registered themselves'
const joinedTextOf = (s: NotificationSubjectUser) =>
  s.github_login
    ? `(@${s.username}, GitHub @${s.github_login}) registered themselves`
    : `(@${s.username}) registered themselves`

// A `daily_reminder` opens today's Daily page: the server link is used only when it is exactly
// `/daily`, anything else (another path, an absolute URL) still opens `/daily` (T-05.4-46).
const dailyLinkOf = (n: Notification) => (n.link === getRouteDaily() ? n.link : getRouteDaily())

// The neutral reason tag of a ticket row (UI-SPEC Bell, T18, T19), between the key tag and the
// actor. Only these reasons get one; every other reason renders exactly as before.
const REASON_TAG: Partial<Record<NotificationReason, { icon: ReactNode; text: string }>> = {
  blocked_on_you: { icon: <WarningOutlined />, text: 'Blocked on you' },
  review_requested: { icon: <EyeOutlined />, text: 'Review requested' },
}
const reasonTagOf = (n: Notification) => (n.reason ? REASON_TAG[n.reason] : undefined)

const isMeetingReason = (reason: NotificationReason | undefined) =>
  reason !== undefined && MEETING_REASONS.includes(reason)

// A meeting notice opens its occurrence (the Drawer route) only when the link is exactly
// `/meetings?occ=<id>:<YYYY-MM-DD>` and the meeting is still there for the reader; anything else
// (another path, an absolute URL, extra parameters) opens `/meetings` (D-17, D-21, T-07-64).
const MEETING_LINK = /^\/meetings\?occ=\d{1,15}:\d{4}-\d{2}-\d{2}$/
const meetingLinkOf = (n: Notification) =>
  n.meeting && typeof n.link === 'string' && MEETING_LINK.test(n.link) ? n.link : getRouteMeetings()

const targetOf = (n: Notification) => {
  if (n.event) return getRouteTicket(keyOf(n.event))
  if (n.reason === 'member_joined') return usersLinkOf(n)
  if (n.reason === 'daily_reminder') return dailyLinkOf(n)
  if (isMeetingReason(n.reason)) return meetingLinkOf(n)
  return reportLinkOf(n)
}

// A row renders when it has a ticket event, or is one of the event-less notices: the
// `report_reminder` (D-06), the leads' `member_joined` (D-21), the `daily_reminder` (D-16) or one of
// the five meeting notices (Phase 7 D-21). An event-less notice of a reason this build doesn't know
// is skipped rather than mislabelled.
const isShown = (n: Notification) =>
  n.event != null ||
  n.reason === 'report_reminder' ||
  n.reason === 'member_joined' ||
  n.reason === 'daily_reminder' ||
  isMeetingReason(n.reason)

const isInstant = (value: unknown): value is string =>
  typeof value === 'string' && !Number.isNaN(Date.parse(value))

/**
 * What a `meeting_changed` notice says happened: its payload's `change` (R1), else, on an older
 * notice, a series scope is `retimed`, an occurrence with `old_start: null` is `back_on` (a restore
 * after a skip, the server's rule) and the rest `moved`.
 */
const changeOf = (p: NotificationMeetingPayload): string => {
  if (p.change === 'moved' || p.change === 'back_on' || p.change === 'retimed') return p.change
  if (p.scope === 'series') return 'retimed'
  return 'old_start' in p && p.old_start === null ? 'back_on' : 'moved'
}

/** The occurrence is off now: skipped, or cancelled with its series. */
const isOff = (occ: NotificationOccurrence) => occ.status === 'skipped' || occ.status === 'cancelled'

/**
 * The 15-minute reminder's **Join** stays while its call is still on (R1 WR-05): only for an
 * occurrence the server still names (R2 WR-01: `occurrence: null` is "a date the series no longer
 * has", so no Join), not skipped, cancelled or moved since the reminder (the reminder's start is
 * not the occurrence's now), and only until the occurrence's real end.
 */
const joinOpen = (occ: NotificationOccurrence | null, start: string, now: number): boolean => {
  if (!occ || isOff(occ)) return false
  if (Date.parse(occ.start) !== Date.parse(start)) return false
  return now < Date.parse(occ.end)
}

interface MeetingNotice {
  /** The Reminder tag (`meeting_reminder`), else the Meeting tag. */
  reminder: boolean
  /** The sentence, or null when the meeting is gone or the payload lacks what it needs. */
  text: ReactNode | null
  /** `meeting_rsvp`: the reason, as the second line. */
  second?: string | null
  /** The 15-minute reminder's call link, while the meeting has not ended (https only). */
  joinUrl?: string | null
}

/**
 * The wording of a meeting notice (UI-SPEC "Bell", D-21, U35): every time in the reader's zone
 * (weekday on), with "(your time)" only when the organizer's wall time differs. The title is the
 * live one (`meeting.title`); a reader taken off a meeting may no longer see it (`meeting` null),
 * so that notice alone falls back to the title the payload kept for them. Titles, names and
 * reasons are people-written: they only ever reach React text.
 */
const describeMeetingNotice = (n: Notification, viewerZone: string, now: number): MeetingNotice => {
  const p = n.payload ?? {}
  const reminder = n.reason === 'meeting_reminder'
  const removed = n.reason === 'meeting_cancelled' && p.scope === 'removed'
  const title = n.meeting?.title ?? (removed && typeof p.title === 'string' ? p.title : null)
  if (!title) return { reminder, text: null }

  const organizerZone = n.meeting?.tz ?? viewerZone
  const yours = (iso: string) =>
    formatMeetingTime(iso, { viewerZone, organizerZone }).hint ? ' (your time)' : ''
  const date = (iso: string) => formatMeetingDate(iso, viewerZone, now)
  const clock = (iso: string) => `${formatClock(new Date(iso), viewerZone)}${yours(iso)}`
  const weekday = (iso: string) => date(iso).slice(0, 3)
  const start = isInstant(p.start) ? p.start : null
  const year = Number(dayKeyOf(now, viewerZone).slice(0, 4))
  const originalDay = isDayKey(p.occurrence_date) ? formatDayKey(p.occurrence_date, year) : null
  const dayOf = (iso: string | null) => (iso ? date(iso) : originalDay)
  const t = <Text strong>{title}</Text>
  const line = (content: ReactNode): MeetingNotice => ({ reminder, text: <Text>{content}</Text> })

  if (removed) return line(<>You&apos;re no longer invited to {t}.</>)

  switch (n.reason) {
    case 'meeting_created': {
      if (!start) return { reminder, text: null }
      const recurrence = p.recurrence ?? n.meeting?.recurrence
      if (recurrence === 'weekly') {
        return line(<>New meeting: {t}, every {weekday(start)} at {clock(start)}, first on {date(start)}.</>)
      }
      if (recurrence === 'biweekly') {
        return line(
          <>New meeting: {t}, every 2 weeks on {weekday(start)} at {clock(start)}, first on {date(start)}.</>,
        )
      }
      return line(<>New meeting: {t}, {date(start)} {clock(start)}.</>)
    }
    case 'meeting_changed': {
      if (!start) return { reminder, text: null }
      const change = changeOf(p)
      if (change === 'retimed') {
        return line(<>{t} now starts at {weekday(start)} {clock(start)}, from {date(start)}.</>)
      }
      // A skipped occurrence happening again did not move from anywhere (R1 api-notify WR-05).
      if (change === 'back_on') return line(<>{t} is back on, {date(start)} {clock(start)}.</>)
      const from = dayOf(isInstant(p.old_start) ? p.old_start : null)
      if (!from) return { reminder, text: null }
      return line(<>{t} on {from} moved to {date(start)} {clock(start)}.</>)
    }
    case 'meeting_cancelled': {
      if (p.scope === 'series') return line(<>{t} is cancelled.</>)
      const day = dayOf(start)
      if (!day) return { reminder, text: null }
      return line(<>{t} on {day} is off.</>)
    }
    case 'meeting_reminder': {
      if (!start) return { reminder, text: null }
      // R2 WR-06: the time as the occurrence stands now, not as the reminder was written. An
      // occurrence skipped or cancelled since reads as off (the cancelled wording), with no Join.
      const occurrence = n.meeting?.occurrence ?? null
      if (occurrence && isOff(occurrence)) {
        const day = dayOf(start)
        return day ? line(<>{t} on {day} is off.</>) : { reminder, text: null }
      }
      const at = occurrence && isInstant(occurrence.start) ? occurrence.start : start
      const moved = Date.parse(at) !== Date.parse(start)
      if (p.lead === '15m' && !moved) {
        const url = n.meeting?.call_url
        const open = joinOpen(occurrence, start, now)
        return { ...line(<>{t} in 15 minutes.</>), joinUrl: open && isSafeCallUrl(url) ? url : null }
      }
      const today = dayKeyOf(now, viewerZone)
      const day = dayKeyOf(at, viewerZone)
      const when =
        day === today ? 'today at' : day === shiftDayKey(today, 1) ? 'tomorrow at' : `on ${date(at)} at`
      return line(<>{t} {when} {clock(at)}</>)
    }
    case 'meeting_rsvp': {
      const day = dayOf(start)
      if (!day) return { reminder, text: null }
      const name = n.subject_user?.name || 'Someone'
      return {
        ...line(<><Text strong>{name}</Text> can&apos;t make {t} on {day}.</>),
        second: typeof p.reason === 'string' && p.reason ? p.reason : null,
      }
    }
    default:
      return { reminder, text: null }
  }
}

/** The 15-minute reminder's **Join**: a link button in a new tab, outside the row's button (U34). */
const BellJoin = ({ url }: { url: string }) => {
  const hintId = useId()
  return (
    <>
      <Button
        type="link"
        size="small"
        icon={<VideoCameraOutlined aria-hidden />}
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        aria-describedby={hintId}
        style={{ paddingInline: 0 }}
      >
        Join
      </Button>
      <VisuallyHidden id={hintId}>(opens in a new tab)</VisuallyHidden>
    </>
  )
}

export const NotificationsPanel = ({ open, onClose }: Props) => {
  const navigate = useNavigate()
  const { token } = theme.useToken()
  const { nameOf } = useUsersById()
  const me = useSelector(selectUser)
  const viewerZone = me?.timezone || browserZone() || 'UTC'
  // The meeting rows' clock (Join turns off when the meeting ends); it ticks only while open.
  const now = useMinuteClock(open)
  const { data: raw, isLoading } = useListNotificationsQuery({ limit: 50 }, { skip: !open })
  const data = raw?.filter(isShown)
  const [markRead] = useMarkReadMutation()
  const [markAllRead] = useMarkAllReadMutation()

  const clickThrough = async (n: Notification) => {
    if (!n.read_at) await markRead([n.id]).unwrap().catch(() => {})
    navigate(targetOf(n))
    onClose()
  }

  return (
    <Drawer
      open={open}
      onClose={onClose}
      title="Notifications"
      width={420}
      extra={
        <Button type="link" icon={<CheckOutlined />} onClick={() => markAllRead()}>
          Mark all read
        </Button>
      }
    >
      {isLoading && <Spin />}
      {data && data.length === 0 && <Empty description="You're all caught up." />}
      {data && data.length > 0 && (
        <Flex vertical>
          {data.map((n, i) => {
            const event = n.event
            const described = event ? describeEvent(event, nameOf) : null
            // D-21 / U25: only `mention` has its own copy; every other reason (and none) keeps
            // the shared describeEvent summary. The excerpt is people-written text: React text only.
            const isMention = event != null && n.reason === 'mention'
            const excerpt = isMention ? String(event.payload_json.excerpt ?? '') : ''
            const reasonTag = event ? reasonTagOf(n) : undefined
            const meeting = isMeetingReason(n.reason) ? describeMeetingNotice(n, viewerZone, now) : null
            return (
              // The unread tint and the divider live on the wrapper, so the 15-minute reminder's
              // Join sits inside the row's tint but outside its button (U34: no nested controls).
              <div
                key={n.id}
                style={{
                  // Theme tokens so unread rows follow dark mode (UI-REVIEW fix 1).
                  background: n.read_at ? undefined : token.colorWarningBg,
                  borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
                }}
              >
                <Flex
                  vertical
                  gap={4}
                  role="button"
                  tabIndex={0}
                  style={{
                    cursor: 'pointer',
                    padding: 16,
                    ...(meeting?.joinUrl ? { paddingBottom: 4 } : {}),
                  }}
                  onClick={() => clickThrough(n)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault()
                      clickThrough(n)
                    }
                  }}
                >
                  {event && described ? (
                    <span>
                      <Tag color="blue">{keyOf(event)}</Tag>
                      {reasonTag && <Tag icon={reasonTag.icon}>{reasonTag.text}</Tag>}
                      <Text strong>{described.actor}</Text>{' '}
                      <Text>{isMention ? 'mentioned you' : described.summary}</Text>
                    </span>
                  ) : meeting ? (
                    // A meeting notice (D-21, U34-U36): the Meeting or Reminder tag and the sentence
                    // in the reader's zone; long titles, names and reasons wrap inside the drawer.
                    <span data-meeting-text="" style={{ overflowWrap: 'anywhere' }}>
                      {meeting.reminder && meeting.text ? (
                        <Tag icon={<ClockCircleOutlined aria-hidden />}>Reminder</Tag>
                      ) : (
                        <Tag icon={<CalendarOutlined aria-hidden />}>Meeting</Tag>
                      )}
                      {meeting.text ?? <Text>A meeting notice.</Text>}
                    </span>
                  ) : n.reason === 'member_joined' ? (
                    // The leads' notice that someone registered themselves (D-32, U34). Names and
                    // logins are people-written: React text only. A 200-character name with no
                    // spaces wraps inside the drawer instead of pushing it sideways.
                    <span style={{ overflowWrap: 'anywhere' }}>
                      <Tag icon={<UserAddOutlined />}>New member</Tag>
                      {n.subject_user ? (
                        <>
                          <Text strong>{n.subject_user.name}</Text>{' '}
                          <Text>{joinedTextOf(n.subject_user)}</Text>
                        </>
                      ) : (
                        <Text>{SUBJECT_GONE_TEXT}</Text>
                      )}
                    </span>
                  ) : n.reason === 'daily_reminder' ? (
                    // The 13:00 daily reminder (D-16, U32): a Daily tag, and the click opens /daily.
                    <span>
                      <Tag icon={<CarryOutOutlined aria-hidden />}>Daily</Tag>
                      <Text>{DAILY_REMINDER_TEXT}</Text>
                    </span>
                  ) : (
                    // The event-less `report_reminder` row (D-06): no ticket, so a neutral Report tag
                    // replaces the key tag, and the click opens the report.
                    <span>
                      <Tag icon={<FileTextOutlined />}>Report</Tag>
                      <Text>{REMINDER_TEXT}</Text>
                    </span>
                  )}
                  {isMention && excerpt && (
                    <Text type="secondary" ellipsis>
                      {excerpt}
                    </Text>
                  )}
                  {meeting?.second && (
                    <Text type="secondary" ellipsis style={{ fontSize: token.fontSizeSM }}>
                      {meeting.second}
                    </Text>
                  )}
                  <Text type="secondary">{new Date(n.created_at).toLocaleString()}</Text>
                </Flex>
                {meeting?.joinUrl && (
                  <div style={{ padding: '0 16px 12px' }}>
                    <BellJoin url={meeting.joinUrl} />
                  </div>
                )}
              </div>
            )
          })}
        </Flex>
      )}
    </Drawer>
  )
}
