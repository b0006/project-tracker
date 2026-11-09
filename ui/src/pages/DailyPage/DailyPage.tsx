import { Flex, Typography, theme } from 'antd'
import {
  formatDayShort,
  formatTeamTime,
  teamZoneLabel,
  useGetMyDailyQuery,
} from '@/entities/Daily'
import { PostDailyForm } from '@/features/PostDaily'
import { DailyDayView } from '@/widgets/DailyFeed'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'

const { Title, Text } = Typography

/**
 * The async daily (D-13; UI-SPEC "Daily page (/daily)", Interaction Contract 6): today's form for
 * everyone, and under it (24px) the team's posts for the day with who has not posted (05.4-11).
 * The person history arrives in 05.4-12.
 */
export const DailyPage = () => {
  useDocumentTitle(`Daily · ${APP_NAME}`)
  const { token } = theme.useToken()
  // The same `GET /daily/me` the form reads (one request): the team day, due time and zone.
  const { data } = useGetMyDailyQuery()
  const zone = teamZoneLabel(data?.tz)
  return (
    <Flex vertical gap={24}>
      <div style={{ minWidth: 0 }}>
        <Flex align="baseline" gap={8} wrap>
          <Title level={3} style={{ margin: 0 }}>
            Daily
          </Title>
          {data && (
            // Every daily time in TEAM_TZ, the zone named once here (U12).
            <Text type="secondary">
              {formatDayShort(data.day)} · due {formatTeamTime(data.due_at, data.tz)}
              {zone ? ` ${zone} time` : ''}
            </Text>
          )}
        </Flex>
        <Text type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
          Progress, blockers and help, written once a day instead of a meeting. Mention tickets as
          UL-41.
        </Text>
      </div>
      <PostDailyForm />
      <DailyDayView />
    </Flex>
  )
}
