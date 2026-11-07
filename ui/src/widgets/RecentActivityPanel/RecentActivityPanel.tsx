import { Card, Empty, List, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import type { ActivityEvent } from '@/entities/Notification'
import { formatTicketKey } from '@/entities/Ticket'
import { getRouteTicket } from '@/shared/const/router'

const { Text } = Typography

interface Props {
  title: string
  events: ActivityEvent[]
  emptyText: string
}

const keyOf = (e: ActivityEvent) => e.ticket_key || formatTicketKey(e.ticket_id)

function summarize(e: ActivityEvent): string {
  const p = (e.payload_json ?? {}) as Record<string, unknown>
  switch (e.kind) {
    case 'CREATE': return `created: ${String(p.title ?? '')}`
    case 'STATUS_CHANGE': return `status ${p.from} → ${p.to}`
    case 'ASSIGNEE_CHANGE': return `reassigned`
    case 'COMMENT_ADD': return `commented: "${String(p.excerpt ?? '')}"`
    case 'ATTACHMENT_ADD': return `attached ${String(p.filename ?? '')}`
    case 'CLOSE': return `closed`
    case 'REOPEN': return `reopened`
    default: return e.kind.toLowerCase().replace(/_/g, ' ')
  }
}

export const RecentActivityPanel = ({ title, events, emptyText }: Props) => (
  <Card title={title} size="small">
    {events.length === 0 ? (
      <Empty description={emptyText} />
    ) : (
      <List
        size="small"
        dataSource={events}
        renderItem={(e) => (
          <List.Item>
            <Link to={getRouteTicket(keyOf(e))} style={{ flex: 1 }}>
              <Tag color="blue">{keyOf(e)}</Tag>
              <Text>{summarize(e)}</Text>
            </Link>
            <Text type="secondary">{new Date(e.created_at).toLocaleString()}</Text>
          </List.Item>
        )}
      />
    )}
  </Card>
)
