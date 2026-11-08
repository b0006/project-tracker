import { Button, Drawer, Empty, Flex, Spin, Tag, Typography, theme } from 'antd'
import { CheckOutlined, FileTextOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  describeEvent,
  useListNotificationsQuery,
  useMarkAllReadMutation,
  useMarkReadMutation,
  type ActivityEvent,
  type Notification,
} from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteReport, getRouteTicket } from '@/shared/const/router'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

const keyOf = (event: ActivityEvent) => event.ticket_key || formatTicketKey(event.ticket_id)

// D-06 (UI-SPEC U27), verbatim.
const REMINDER_TEXT = 'Your weekly report draft is ready — review and submit it.'

// An event-less notice opens the server's in-app link only when it is exactly the report, with an
// optional cycle key (`/report`, `/report?cycle=current|previous|2026-W46`). Anything else, such as
// `/report/team` (lead-only) or a dot-segment path like `/report/../users`, falls back to `/report`
// (ui2 IN-02).
const REPORT_LINK = /^\/report(?:\?cycle=(?:current|previous|\d{4}-W\d{2}))?$/
const reportLinkOf = (n: Notification) =>
  typeof n.link === 'string' && REPORT_LINK.test(n.link) ? n.link : getRouteReport()

const targetOf = (n: Notification) => (n.event ? getRouteTicket(keyOf(n.event)) : reportLinkOf(n))

// A row renders when it has a ticket event, or is the event-less `report_reminder` (D-06). An
// event-less notice of a reason this build doesn't know is skipped rather than mislabelled.
const isShown = (n: Notification) => n.event != null || n.reason === 'report_reminder'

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
                    <Text strong>{described.actor}</Text>{' '}
                    <Text>{isMention ? 'mentioned you' : described.summary}</Text>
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
