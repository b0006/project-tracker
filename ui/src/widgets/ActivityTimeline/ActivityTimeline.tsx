import { Empty, Timeline, Typography } from 'antd'
import type { ActivityEvent } from '@/entities/Notification'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

function summarize(e: ActivityEvent): string {
  const p = (e.payload_json ?? {}) as Record<string, unknown>
  switch (e.kind) {
    case 'CREATE': return `created the ticket`
    case 'EDIT': return `edited ${String(p.field ?? 'ticket')}`
    case 'STATUS_CHANGE': return `status ${p.from} → ${p.to}`
    case 'ASSIGNEE_CHANGE': return `assignee changed`
    case 'AREA_CHANGE': return `area ${p.from} → ${p.to}`
    case 'PRIORITY_CHANGE': return `priority ${p.from} → ${p.to}`
    case 'TYPE_CHANGE': return `type ${p.from} → ${p.to}`
    case 'LABEL_CHANGE': return `labels updated`
    case 'COMMENT_ADD': return `commented: "${String(p.excerpt ?? '')}"`
    case 'COMMENT_EDIT': return `edited a comment`
    case 'COMMENT_DELETE': return `deleted a comment`
    case 'ATTACHMENT_ADD': return `attached ${String(p.filename ?? '')}`
    case 'ATTACHMENT_DELETE': return `removed ${String(p.filename ?? 'attachment')}`
    case 'CLOSE': return `closed`
    case 'REOPEN': return `reopened`
    default: return e.kind.toLowerCase().replace(/_/g, ' ')
  }
}

interface Props {
  events: ActivityEvent[]
}

export const ActivityTimeline = ({ events }: Props) => {
  const { nameOf } = useUsersById()

  if (events.length === 0) {
    return <Empty description="No activity yet." />
  }

  return (
    <Timeline
      items={events.map((e) => ({
        children: (
          <div>
            <Text strong>{nameOf(e.actor_id)}</Text>{' '}
            <Text>{summarize(e)}</Text>
            <br />
            <Text type="secondary" style={{ fontSize: 12 }}>
              {new Date(e.created_at).toLocaleString()}
            </Text>
          </div>
        ),
      }))}
    />
  )
}
