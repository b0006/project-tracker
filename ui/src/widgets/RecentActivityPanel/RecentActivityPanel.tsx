import { Card, Empty, List, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { describeEvent, type ActivityEvent } from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  title: string
  events: ActivityEvent[]
  emptyText: string
}

const keyOf = (e: ActivityEvent) => e.ticket_key || formatTicketKey(e.ticket_id)

export const RecentActivityPanel = ({ title, events, emptyText }: Props) => {
  const { nameOf } = useUsersById()
  const { language } = useLanguageContext()
  return (
    <Card title={title} size="small">
      {events.length === 0 ? (
        <Empty description={emptyText} />
      ) : (
        <List
          size="small"
          dataSource={events}
          renderItem={(e) => {
            const { actor, summary } = describeEvent(e, nameOf, language)
            return (
              <List.Item>
                <Link to={getRouteTicket(keyOf(e))} style={{ flex: 1 }}>
                  <Tag color="blue">{keyOf(e)}</Tag>
                  <Text strong>{actor}</Text> <Text>{summary}</Text>
                </Link>
                <Text type="secondary">{new Date(e.created_at).toLocaleString()}</Text>
              </List.Item>
            )
          }}
        />
      )}
    </Card>
  )
}
