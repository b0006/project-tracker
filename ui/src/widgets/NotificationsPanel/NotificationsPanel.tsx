import { Button, Drawer, Empty, Flex, Spin, Tag, Typography, theme } from 'antd'
import { CheckOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  describeEvent,
  useListNotificationsQuery,
  useMarkAllReadMutation,
  useMarkReadMutation,
  type Notification,
} from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

const keyOf = (n: Notification) => n.event.ticket_key || formatTicketKey(n.event.ticket_id)

export const NotificationsPanel = ({ open, onClose }: Props) => {
  const navigate = useNavigate()
  const { token } = theme.useToken()
  const { nameOf } = useUsersById()
  const { data, isLoading } = useListNotificationsQuery({ limit: 50 }, { skip: !open })
  const [markRead] = useMarkReadMutation()
  const [markAllRead] = useMarkAllReadMutation()

  const clickThrough = async (n: Notification) => {
    if (!n.read_at) await markRead([n.id]).unwrap().catch(() => {})
    navigate(getRouteTicket(keyOf(n)))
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
            const { actor, summary } = describeEvent(n.event, nameOf)
            // D-21 / U25: only `mention` has its own copy; every other reason (and none) keeps
            // the shared describeEvent summary. The excerpt is people-written text: React text only.
            const isMention = n.reason === 'mention'
            const excerpt = isMention ? String(n.event.payload_json.excerpt ?? '') : ''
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
                <span>
                  <Tag color="blue">{keyOf(n)}</Tag>
                  <Text strong>{actor}</Text> <Text>{isMention ? 'mentioned you' : summary}</Text>
                </span>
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
