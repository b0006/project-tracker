import { useEffect } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Flex, Grid, Select, Typography, theme } from 'antd'
import {
  formatDayShort,
  formatTeamTime,
  isDay,
  MIN_DAY,
  teamZoneLabel,
  useGetDailyDayQuery,
  useGetMyDailyQuery,
} from '@/entities/Daily'
import { selectUser } from '@/entities/User'
import { PostDailyForm } from '@/features/PostDaily'
import {
  DailyDayView,
  DailyHistory,
  DailyHistoryHeading,
  DayNavigator,
  HistoryNotFound,
} from '@/widgets/DailyFeed'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDaily } from '@/shared/const/router'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

// A user id or `me` (U21 for people): anything else never reaches the server.
const USER_RE = /^(\d+|me)$/

/**
 * The async daily (D-13; UI-SPEC "Daily page (/daily)", Interaction Contracts 1 and 6): today's
 * form, then the day navigator and the team's posts for the day with who has not posted
 * (05.4-11). `?day=` shows a past day, read-only, with no form (D-10). `?user=` switches to that
 * person's history (05.4-12, D-12): no form, no navigator, no edit control; it wins over `?day=`.
 * The Person history Select (the day view's people) sits in the header row on both views.
 *
 * `?day=` must be a strict `YYYY-MM-DD`, a real date, from `MIN_DAY` up to the server's today (from `/daily/me`,
 * else the last `/daily` answer; never the browser's date). A malformed or future value is
 * replaced by today (`replace`) before any request for it (U21); the server re-checks
 * (`invalid_day`). `?user=` must be all digits or `me`; anything else is the 404 Result with no
 * request (T-05.4-58); the server re-checks and answers 404 for unknown and system people.
 */
export const DailyPage = () => {
  const { language, t } = useLanguageContext()
  useDocumentTitle(`${t('nav.daily')} · ${APP_NAME}`)
  const { token } = theme.useToken()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const screens = Grid.useBreakpoint()
  const me = useSelector(selectUser)
  // The same `GET /daily/me` the form reads (one request): the team day, due time and zone.
  const { data, isError: meFailed } = useGetMyDailyQuery()
  const zone = teamZoneLabel(data?.tz)

  // `?user=`: the history view. Checked before any request (T-05.4-58).
  const person = params.get('user')
  const history = person !== null
  const personOk = person !== null && USER_RE.test(person)
  // The history view ignores `?day=` (no day view, no navigator there).
  const asked = history ? null : params.get('day')
  const today = data?.day
  const bad =
    asked !== null &&
    (!isDay(asked) || asked < MIN_DAY || (today !== undefined && asked > today))
  // A well-formed day waits for today before its request, unless `/daily/me` failed (then the
  // server's own check answers).
  const waiting = asked !== null && !bad && today === undefined && !meFailed
  const day = asked ?? undefined
  // The day view's own answer (same cache entry, no second request), for today when
  // `/daily/me` did not load.
  // The same entry also lists the people for the Person history Select (active, non-system).
  const { viewToday, people } = useGetDailyDayQuery(
    { day },
    {
      skip: bad || waiting,
      selectFromResult: (r) => ({
        viewToday: r.currentData?.today,
        people: r.currentData?.people,
      }),
    },
  )
  const knownToday = today ?? viewToday
  const onToday = asked === null || asked === knownToday

  useEffect(() => {
    if (bad) navigate(getRouteDaily(), { replace: true })
  }, [bad, navigate])

  // A push, so Back returns to the day before; today drops `?day=`.
  const goToDay = (next: string) =>
    navigate(getRouteDaily(next === knownToday ? {} : { day: next }))
  // A push too, so Back returns to the day or the person before.
  const goToPerson = (id: number) => navigate(getRouteDaily({ user: id }))
  const selected =
    person === 'me' ? me?.id : personOk && person !== null ? Number(person) : undefined
  const options = (people ?? []).map((p) => ({
    value: p.user.id,
    label: p.user.name,
  }))
  const personSelect = (
    <Select
      aria-label={t('daily.personHistoryAria')}
      placeholder={t('daily.personHistoryPlaceholder')}
      showSearch
      optionFilterProp="label"
      options={options}
      value={options.some((o) => o.value === selected) ? selected : undefined}
      onChange={(id: number) => goToPerson(id)}
      style={{ width: screens.md ? 240 : '100%' }}
    />
  )

  // One tree for both views, with the form always in the same place: it stays mounted (hidden)
  // off today and on a person's history, so typed text survives Previous day, the date input,
  // the Person history Select and a name link, and is still there back on today (U19 rules out
  // a route guard; these moves stay on this page). Hidden, it is also `inert` (nothing in it
  // takes focus), blurs a field that had focus, and stops its clock and focus refetches.
  const formHidden = history || !onToday
  return (
    <Flex vertical gap={24}>
      <Flex justify="space-between" align="flex-start" gap={16} wrap>
        <div style={{ minWidth: 0, flex: '1 1 auto' }}>
          {history ? (
            <DailyHistoryHeading user={person} skip={!personOk} />
          ) : (
            <>
              <Flex align="baseline" gap={8} wrap>
                <Title level={3} style={{ margin: 0 }}>
                  {t('nav.daily')}
                </Title>
                {data && (
                  // Every daily time in TEAM_TZ, the zone named once here (U12); the zone label is
                  // data, the words around it translate.
                  <Text type="secondary">
                    {zone
                      ? t('daily.dueLineZone', {
                          day: formatDayShort(data.day, undefined, language),
                          due: formatTeamTime(data.due_at, data.tz),
                          zone,
                        })
                      : t('daily.dueLine', {
                          day: formatDayShort(data.day, undefined, language),
                          due: formatTeamTime(data.due_at, data.tz),
                        })}
                  </Text>
                )}
              </Flex>
              <Text type="secondary" style={{ display: 'block', fontSize: token.fontSizeSM }}>
                {t('daily.intro')}
              </Text>
            </>
          )}
        </div>
        {personSelect}
      </Flex>
      <div hidden={formHidden} inert={formHidden}>
        <PostDailyForm hidden={formHidden} />
      </div>
      {history ? (
        personOk ? (
          <DailyHistory key={person} user={person} />
        ) : (
          <HistoryNotFound />
        )
      ) : (
        <>
          {knownToday && (
            <DayNavigator
              day={asked && !bad ? asked : knownToday}
              today={knownToday}
              onChange={goToDay}
            />
          )}
          <DailyDayView day={day} skip={bad || waiting} />
        </>
      )}
    </Flex>
  )
}
