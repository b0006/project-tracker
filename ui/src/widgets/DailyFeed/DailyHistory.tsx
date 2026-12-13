import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Alert, Breadcrumb, Button, Card, Flex, Result, Skeleton, Typography, theme } from 'antd'
import {
  DailyPostBody,
  formatDayShort,
  formatTeamTime,
  isWeekday,
  shiftDay,
  useGetDailyHistoryQuery,
  useGetMyDailyQuery,
  type DailyHistoryResponse,
  type DailyPost,
} from '@/entities/Daily'
import { getErrorCode } from '@/shared/api'
import { getRouteDaily } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

/** Days per history window (UI-SPEC §6: `limit=14`); "Show older dailies" asks for the next 14. */
export const HISTORY_DAYS = 14

const WRAP = { minWidth: 0, overflowWrap: 'anywhere' } as const

// One argument shape for every subscriber of a window, so the page heading, the list and its
// first window share one cache entry (one request).
const historyArgs = (user: string, before?: string) =>
  before ? { user, before, limit: HISTORY_DAYS } : { user, limit: HISTORY_DAYS }

/** A 404 `not_found` from the server: an unknown person or the system account. */
const isNotFound = (error: unknown) =>
  getErrorCode(error) === 'not_found' || (error as { status?: unknown } | undefined)?.status === 404

type Row = { kind: 'post'; post: DailyPost } | { kind: 'gap'; day: string }

/**
 * A window's rows, newest day first: a post card, or a quiet "no daily" row for a weekday
 * without one (U25; weekends omitted). No gap for today on the first window (not missed yet,
 * the due time may still be ahead), and none before the person's first post ever (`older` false:
 * those days are not missed dailies, the person simply had not started).
 */
const windowRows = (data: DailyHistoryResponse, first: boolean): Row[] => {
  const byDay = new Map(data.posts.map((p) => [p.day, p]))
  const oldest = data.posts.reduce<string | undefined>(
    (min, p) => (min === undefined || p.day < min ? p.day : min),
    undefined,
  )
  const rows: Row[] = []
  // `shiftDay` returns its input for a malformed day; the guard stops the loop then.
  for (let day = data.to_day; day >= data.from_day;) {
    const post = byDay.get(day)
    if (post) rows.push({ kind: 'post', post })
    else {
      const today = first && day === data.to_day
      const beforeFirstPost = !data.older && (oldest === undefined || day < oldest)
      if (!today && !beforeFirstPost && isWeekday(day)) rows.push({ kind: 'gap', day })
    }
    const next = shiftDay(day, -1)
    if (next === day) break
    day = next
  }
  return rows
}

const Loading = () => (
  <Flex vertical gap={16} data-testid="daily-history-loading">
    <Skeleton active paragraph={{ rows: 3 }} />
    <Skeleton active paragraph={{ rows: 3 }} />
  </Flex>
)

/** History 404 (UI-SPEC copy): an unknown or malformed person, with the way back to today. */
export const HistoryNotFound = () => {
  const navigate = useNavigate()
  const { t } = useLanguageContext()
  return (
    <Result
      status="404"
      title={t('daily.personNotFound')}
      style={{ paddingTop: 48 }}
      extra={
        <Button type="primary" onClick={() => navigate(getRouteDaily())}>
          {t('daily.backToToday')}
        </Button>
      }
    />
  )
}

/**
 * The history view's heading (UI-SPEC "History view title"): Breadcrumb **Daily** › {name} and the
 * title "{name}'s dailies". The name comes from the history answer (the same cache entry as the
 * list); until it arrives, and when there is no such person, the plain "Daily" title stays.
 */
export const DailyHistoryHeading = ({ user, skip = false }: { user: string; skip?: boolean }) => {
  const { t } = useLanguageContext()
  const { name } = useGetDailyHistoryQuery(historyArgs(user), {
    skip,
    selectFromResult: (r) => ({ name: r.currentData?.user?.name }),
  })
  return (
    <Flex vertical gap={4} style={{ minWidth: 0 }}>
      <Breadcrumb
        items={[
          { title: <Link to={getRouteDaily()}>{t('nav.daily')}</Link> },
          ...(name ? [{ title: <span style={WRAP}>{name}</span> }] : []),
        ]}
      />
      <Title level={3} style={{ margin: 0, ...WRAP }}>
        {name ? t('daily.dailiesOf', { name }) : t('nav.daily')}
      </Title>
    </Flex>
  )
}

const PostRow = ({ post, tz, today }: { post: DailyPost; tz?: string; today?: string }) => {
  const { language, t } = useLanguageContext()
  return (
    <Card
      size="small"
      title={
        <span style={WRAP}>
          {t('daily.rowPosted', {
            day: formatDayShort(post.day, today, language),
            time: formatTeamTime(post.posted_at, tz),
          })}
        </span>
      }
      styles={{ header: { whiteSpace: 'normal' } }}
    >
      <DailyPostBody post={post} />
    </Card>
  )
}

interface WindowProps {
  data: DailyHistoryResponse
  first: boolean
  last: boolean
  tz?: string
  /** The team's today: a day in another year gets its year (`Mon, Dec 29, 2025`). */
  today?: string
  onOlder: (before: string) => void
}

/** One loaded window: its rows, then (on the last one) Show older dailies or the end line. */
const HistoryWindow = ({ data, first, last, tz, today, onOlder }: WindowProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  return (
    <>
      {windowRows(data, first).map((row) =>
        row.kind === 'post' ? (
          <div key={row.post.id} style={{ minWidth: 0 }}>
            <PostRow post={row.post} tz={tz} today={today} />
          </div>
        ) : (
          <div key={row.day} style={{ minWidth: 0 }}>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM, ...WRAP }}>
              {t('daily.rowNoDaily', { day: formatDayShort(row.day, today, language) })}
            </Text>
          </div>
        ),
      )}
      {last &&
        (data.older ? (
          <div>
            <Button onClick={() => onOlder(data.from_day)}>{t('daily.showOlder')}</Button>
          </div>
        ) : (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('daily.noOlder')}
          </Text>
        ))}
    </>
  )
}

/** An older window (`before` = the previous window's `from_day`), with its own load and error. */
const OlderWindow = ({
  user,
  before,
  ...rest
}: Omit<WindowProps, 'data' | 'first'> & { user: string; before: string }) => {
  const { t } = useLanguageContext()
  const { currentData, isError, isFetching, refetch } = useGetDailyHistoryQuery(
    historyArgs(user, before),
  )
  if (currentData) return <HistoryWindow data={currentData} first={false} {...rest} />
  if (isError) {
    return (
      <Alert
        type="error"
        showIcon
        title={t('daily.historyLoadError')}
        action={
          <Button loading={isFetching} onClick={() => void refetch()}>
            {t('daily.reloadHistory')}
          </Button>
        }
      />
    )
  }
  return <Loading />
}

/**
 * A person's run of dailies on `/daily?user=` (D-12, D-13; UI-SPEC §6, U25): post cards titled
 * `{Tue, Nov 10} · posted 10:42` newest first, the weekdays without a post as quiet one-line
 * "no daily" rows (weekends left out; no counts, no streaks: missed dailies stay the lead's
 * judgment), 14 days per window and **Show older dailies** for the next (`before` = the oldest
 * loaded day), with no total and no jump-to-date. Read-only, your own posts too (D-10): no form,
 * no edit control. Text only through `DailyPostBody` (sanitised Markdown); names as React text.
 * `user` is a checked id or `me` (the page answers a malformed one without a request); the
 * server's 404 for an unknown or system person shows the same Result. Mount with `key={user}`
 * so a person change starts from the newest window.
 */
export const DailyHistory = ({ user }: { user: string }) => {
  const [befores, setBefores] = useState<string[]>([])
  const { t } = useLanguageContext()
  // The team zone for post times, from the `/daily/me` the page already reads (no history tz).
  const { data: mine } = useGetMyDailyQuery()
  const { currentData, error, isError, isFetching, refetch } = useGetDailyHistoryQuery(
    historyArgs(user),
    {
      refetchOnMountOrArgChange: true,
    },
  )
  const tz = mine?.tz
  // The first window ends on the team's today; `/daily/me` says so too.
  const today = mine?.day ?? currentData?.to_day

  if (!currentData) {
    if (!isError) return <Loading />
    if (isNotFound(error)) return <HistoryNotFound />
    return (
      <Alert
        type="error"
        showIcon
        title={t('daily.historyLoadError')}
        action={
          <Button loading={isFetching} onClick={() => void refetch()}>
            {t('daily.reloadHistory')}
          </Button>
        }
      />
    )
  }

  const name = currentData.user?.name ?? t('daily.thisPerson')
  if (currentData.posts.length === 0 && !currentData.older) {
    return <Text strong style={WRAP}>{t('daily.noPostsYet', { name })}</Text>
  }

  const older = (before: string) =>
    setBefores((list) => (list.includes(before) ? list : [...list, before]))
  return (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      <HistoryWindow
        data={currentData}
        first
        last={befores.length === 0}
        tz={tz}
        today={today}
        onOlder={older}
      />
      {befores.map((before, i) => (
        <OlderWindow
          key={before}
          user={user}
          before={before}
          last={i === befores.length - 1}
          tz={tz}
          today={today}
          onOlder={older}
        />
      ))}
    </Flex>
  )
}
