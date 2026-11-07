import { Button, Drawer, Empty, List, Spin, Tag, Typography } from 'antd'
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
        <List
          dataSource={data}
          renderItem={(n) => {
            const { actor, summary } = describeEvent(n.event, nameOf)
            return (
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
                      <Text strong>{actor}</Text> <Text>{summary}</Text>
                    </span>
                  }
                  description={<Text type="secondary">{new Date(n.created_at).toLocaleString()}</Text>}
                />
              </List.Item>
            )
          }}
        />
      )}
    </Drawer>
  )
}
