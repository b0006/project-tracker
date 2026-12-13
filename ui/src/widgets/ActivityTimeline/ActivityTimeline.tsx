import { Empty, Timeline, Typography, theme } from 'antd'
import { describeEvent, type ActivityEvent } from '@/entities/Notification'
import { useLanguageContext } from '@/shared/lib/language'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

interface Props {
  events: ActivityEvent[]
}

export const ActivityTimeline = ({ events }: Props) => {
  const { nameOf } = useUsersById()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()

  if (events.length === 0) {
    return <Empty description={t('ticket.activityEmpty')} />
  }

  return (
    <Timeline
      items={events.map((e) => {
        const { actor, summary } = describeEvent(e, nameOf, language)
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
