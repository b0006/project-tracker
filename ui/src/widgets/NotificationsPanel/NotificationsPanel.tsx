import { Button, Drawer, Empty, List, Spin, Tag, Typography } from 'antd'
import { CheckOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  useListNotificationsQuery,
  useMarkAllReadMutation,
  useMarkReadMutation,
  type Notification,
} from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'

const { Text } = Typography

interface Props {
  open: boolean
  onClose: () => void
}

const KIND_LABEL: Record<string, string> = {
  CREATE: 'created',
  EDIT: 'edited',
  STATUS_CHANGE: 'status change',
  ASSIGNEE_CHANGE: 'reassigned',
  COMMENT_ADD: 'commented',
  ATTACHMENT_ADD: 'attached',
  CLOSE: 'closed',
  REOPEN: 'reopened',
}

const keyOf = (n: Notification) => n.event.ticket_key || formatTicketKey(n.event.ticket_id)

function summarize(n: Notification): string {
  const kind = KIND_LABEL[n.event.kind] ?? n.event.kind.toLowerCase()
  const p = n.event.payload_json as Record<string, unknown>
  if (n.event.kind === 'STATUS_CHANGE') return `status: ${p.from} → ${p.to}`
  if (n.event.kind === 'ASSIGNEE_CHANGE') return `assignee changed`
  if (n.event.kind === 'COMMENT_ADD') return `commented: "${String(p.excerpt ?? '')}"`
  if (n.event.kind === 'ATTACHMENT_ADD') return `attached ${String(p.filename ?? '')}`
  return kind
}

export const NotificationsPanel = ({ open, onClose }: Props) => {
  const navigate = useNavigate()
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
        <List
          dataSource={data}
          renderItem={(n) => (
            <List.Item
              style={{
                cursor: 'pointer',
                background: n.read_at ? undefined : 'rgba(250, 219, 20, 0.10)',
                padding: 12,
              }}
              onClick={() => clickThrough(n)}
            >
              <List.Item.Meta
                title={
                  <span>
                    <Tag color="blue">{keyOf(n)}</Tag>
                    <Text>{summarize(n)}</Text>
                  </span>
                }
                description={<Text type="secondary">{new Date(n.created_at).toLocaleString()}</Text>}
              />
            </List.Item>
          )}
        />
      )}
    </Drawer>
  )
}
