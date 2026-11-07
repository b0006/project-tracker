import { Empty, Timeline, Typography, theme } from 'antd'
import { describeEvent, type ActivityEvent } from '@/entities/Notification'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  events: ActivityEvent[]
}

export const ActivityTimeline = ({ events }: Props) => {
  const { nameOf } = useUsersById()
  const { token } = theme.useToken()

  if (events.length === 0) {
    return <Empty description="No activity yet." />
  }

  return (
    <Timeline
      items={events.map((e) => {
        const { actor, summary } = describeEvent(e, nameOf)
        return {
          key: e.id,
          content: (
            <div>
              <Text strong>{actor}</Text>{' '}
              <Text>{summary}</Text>
              <br />
              <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                {new Date(e.created_at).toLocaleString()}
              </Text>
            </div>
          ),
        }
      })}
    />
  )
}
