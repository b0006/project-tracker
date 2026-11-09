import { Button, Drawer, Empty, Flex, Spin, Tag, Typography, theme } from 'antd'
import {
  CarryOutOutlined,
  CheckOutlined,
  EyeOutlined,
  FileTextOutlined,
  UserAddOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  describeEvent,
  useListNotificationsQuery,
  useMarkAllReadMutation,
  useMarkReadMutation,
  type ActivityEvent,
  type Notification,
  type NotificationReason,
  type NotificationSubjectUser,
} from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteDaily, getRouteReport, getRouteTicket, getRouteUsers } from '@/shared/const/router'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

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

const targetOf = (n: Notification) => {
  if (n.event) return getRouteTicket(keyOf(n.event))
  if (n.reason === 'member_joined') return usersLinkOf(n)
  if (n.reason === 'daily_reminder') return dailyLinkOf(n)
  return reportLinkOf(n)
}

// A row renders when it has a ticket event, or is one of the event-less notices: the
// `report_reminder` (D-06), the leads' `member_joined` (D-21) or the `daily_reminder` (D-16). An
// event-less notice of a reason this build doesn't know is skipped rather than mislabelled.
const isShown = (n: Notification) =>
  n.event != null ||
  n.reason === 'report_reminder' ||
  n.reason === 'member_joined' ||
  n.reason === 'daily_reminder'

export const NotificationsPanel = ({ open, onClose }: Props) => {
  const navigate = useNavigate()
  const { token } = theme.useToken()
  const { nameOf } = useUsersById()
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
            return (
              <Flex
                key={n.id}
                vertical
                gap={4}
                role="button"
                tabIndex={0}
                style={{
                  cursor: 'pointer',
                  // Theme tokens so unread rows follow dark mode (UI-REVIEW fix 1).
                  background: n.read_at ? undefined : token.colorWarningBg,
                  padding: 16,
                  borderTop: i === 0 ? undefined : `1px solid ${token.colorBorderSecondary}`,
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
                <Text type="secondary">{new Date(n.created_at).toLocaleString()}</Text>
              </Flex>
            )
          })}
        </Flex>
      )}
    </Drawer>
  )
}
