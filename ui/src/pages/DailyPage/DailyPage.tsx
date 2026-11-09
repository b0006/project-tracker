import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Flex, Typography, theme } from 'antd'
import {
  formatDayShort,
  formatTeamTime,
  isDay,
  teamZoneLabel,
  useGetDailyDayQuery,
  useGetMyDailyQuery,
} from '@/entities/Daily'
import { PostDailyForm } from '@/features/PostDaily'
import { DailyDayView, DayNavigator } from '@/widgets/DailyFeed'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDaily } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'

const { Title, Text } = Typography

/**
 * The async daily (D-13; UI-SPEC "Daily page (/daily)", Interaction Contracts 1 and 6): today's
 * form, then the day navigator and the team's posts for the day with who has not posted
 * (05.4-11). `?day=` shows a past day, read-only, with no form (D-10). The person history
 * arrives in 05.4-12.
 *
 * `?day=` must be a strict `YYYY-MM-DD`, a real date, up to the server's today (from `/daily/me`,
 * else the last `/daily` answer; never the browser's date). A malformed or future value is
 * replaced by today (`replace`) before any request for it (U21); the server re-checks
 * (`invalid_day`).
 */
export const DailyPage = () => {
  useDocumentTitle(`Daily · ${APP_NAME}`)
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  // The same `GET /daily/me` the form reads (one request): the team day, due time and zone.
  const { data, isError: meFailed } = useGetMyDailyQuery()
  const zone = teamZoneLabel(data?.tz)

  const asked = params.get('day')
  const today = data?.day
  const bad = asked !== null && (!isDay(asked) || (today !== undefined && asked > today))
  // A well-formed day waits for today before its request, unless `/daily/me` failed (then the
  // server's own check answers).
  const waiting = asked !== null && !bad && today === undefined && !meFailed
  const day = asked ?? undefined
  // The day view's own answer (same cache entry, no second request), for today when
  // `/daily/me` did not load.
  const { viewToday } = useGetDailyDayQuery(
    { day },
    { skip: bad || waiting, selectFromResult: (r) => ({ viewToday: r.currentData?.today }) },
  )
  const knownToday = today ?? viewToday
  const onToday = asked === null || asked === knownToday

  useEffect(() => {
    if (bad) navigate(getRouteDaily(), { replace: true })
  }, [bad, navigate])

  // A push, so Back returns to the day before; today drops `?day=`.
  const goToDay = (next: string) =>
    navigate(getRouteDaily(next === knownToday ? {} : { day: next }))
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
      {onToday && <PostDailyForm />}
      {knownToday && (
        <DayNavigator
          day={asked && !bad ? asked : knownToday}
          today={knownToday}
          onChange={goToDay}
        />
      )}
      <DailyDayView day={day} skip={bad || waiting} />
    </Flex>
  )
}
