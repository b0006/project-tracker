import { useEffect, useId, useRef, type CSSProperties } from 'react'
import { useSelector } from 'react-redux'
import { Link, useLocation } from 'react-router-dom'
import { Alert, Button, Card, Col, Flex, Row, Skeleton, Tag, Typography, theme } from 'antd'
import {
  DailyPostBody,
  formatDayShort,
  formatTeamTime,
  isAfterDueOnWeekday,
  useGetDailyDayQuery,
  type DailyPost,
  type DailyUser,
} from '@/entities/Daily'
import { selectUser } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import { getRouteDaily } from '@/shared/const/router'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

interface Props {
  /** The server day (`YYYY-MM-DD`) to show; absent: the team's today. */
  day?: string
  /** No request yet (the page is still checking `?day=`): the loading skeletons only. */
  skip?: boolean
}

const WRAP = { minWidth: 0, overflowWrap: 'anywhere' } as const

/** `Today`, `Yesterday` or `Tue, Nov 10` (plus the year when it differs), for the day heading. The
 * relative words come from `formatTeamDay` — plan 13-16 localizes that shared helper and its callers. */
const dayHeading = (day: string, today: string, language: Language) => {
  const label = formatTeamDay(day, today, language)
  return label.charAt(0).toUpperCase() + label.slice(1)
}

/** `Posted 10:42, edited 11:05` when the post was edited (instants compared, not strings). */
const editedTitle = (post: DailyPost, tz: string, language: Language) => {
  const posted = new Date(post.posted_at).getTime()
  const updated = new Date(post.updated_at).getTime()
  if (Number.isNaN(posted) || Number.isNaN(updated) || posted === updated) return undefined
  const at = (iso: string) => formatTeamTime(iso, tz)
  return translate(language, 'daily.postedEdited', {
    posted: at(post.posted_at),
    updated: at(post.updated_at),
  })
}

const PersonLink = ({ user, style }: { user: DailyUser; style?: CSSProperties }) => (
  <Link to={getRouteDaily({ user: user.id })} style={{ ...WRAP, ...style }}>
    {user.name}
  </Link>
)

// `#daily-12` from a link (the Team card's "posted 10:42", a notification): a user id, the
// author of the post card (`id="daily-{post.user.id}"`).
const HASH_RE = /^#daily-\d+$/

const Loading = () => (
  <Flex vertical gap={16}>
    <Skeleton active avatar paragraph={{ rows: 3 }} />
    <Skeleton active avatar paragraph={{ rows: 3 }} />
  </Flex>
)

const PostCard = ({ post, tz, isMe }: { post: DailyPost; tz: string; isMe: boolean }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const nameId = useId()
  return (
    <article
      id={`daily-${post.user.id}`}
      tabIndex={-1}
      aria-labelledby={nameId}
      style={{ height: '100%', outlineOffset: 2 }}
    >
      <Card size="small" style={{ height: '100%' }}>
        <Flex vertical gap={16} style={{ minWidth: 0 }}>
          <Flex align="center" gap={8} style={{ minWidth: 0 }}>
            <UserAvatar name={post.user.name} color={post.user.avatar_color} />
            <Flex align="center" gap={4} wrap style={{ flex: '1 1 auto', minWidth: 0 }}>
              <h3
                id={nameId}
                style={{ margin: 0, fontSize: token.fontSize, fontWeight: 600, ...WRAP }}
              >
                <PersonLink user={post.user} />
              </h3>
              {isMe && <Tag style={{ marginInlineEnd: 0 }}>{t('team.you')}</Tag>}
            </Flex>
            <Text
              type="secondary"
              title={editedTitle(post, tz, language)}
              style={{ fontSize: token.fontSizeSM, flex: 'none' }}
            >
              {formatTeamTime(post.posted_at, tz)}
            </Text>
          </Flex>
          <DailyPostBody post={post} />
        </Flex>
      </Card>
    </article>
  )
}

/**
 * One team day on `/daily` (D-12, D-13; UI-SPEC §6, §12, U23): the day heading with the team's
 * `{posted} of {expected} posted`, the posts as read-only cards in roster (server) order, 2 per
 * row from `lg` and 3 from `xxl`, then the people who have not posted, last. The only count is the
 * team's; nobody gets a per-person count, streak or "late" word. Not posted turns warning text
 * only on today, past the due time, on a weekday (D-11). Past days are read-only like today's
 * other posts (D-10). Empty, loading, load error, refetch error (the posts stay) and `invalid_day`
 * each have their own line; `#daily-{id}` scrolls to that post and focuses it once loaded.
 */
export const DailyDayView = ({ day, skip = false }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const me = useSelector(selectUser)
  const { hash } = useLocation()
  // Teammates post over MCP too, so the day refetches on focus, reconnect and every visit.
  // `currentData`: a new day shows the skeletons, never the previous day's posts.
  const { currentData: data, error, isError, isFetching, refetch } = useGetDailyDayQuery(
    { day },
    { skip, refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )

  // The deep-linked post, once per hash and day (a refetch does not steal focus again).
  const focused = useRef<string | null>(null)
  useEffect(() => {
    if (!data || !HASH_RE.test(hash)) return
    const key = `${data.day}${hash}`
    if (focused.current === key) return
    const card = document.getElementById(hash.slice(1))
    if (!card) return
    focused.current = key
    card.scrollIntoView?.({ block: 'start' })
    card.focus()
  }, [data, hash])

  const reload = (
    <Button loading={isFetching} onClick={() => void refetch()}>
      {t('daily.reloadDailies')}
    </Button>
  )

  if (skip) return <Loading />
  if (!data) {
    if (!isError) return <Loading />
    const code = getErrorCode(error)
    return code === 'invalid_day' ? (
      <Alert type="error" showIcon title={errorMessage('invalid_day', language)} />
    ) : (
      <Alert type="error" showIcon title={t('daily.loadError')} action={reload} />
    )
  }

  const onToday = data.day === data.today
  const heading = dayHeading(data.day, data.today, language)
  const posts = data.people.flatMap((p) => (p.post ? [p.post] : []))
  const missing = data.people.filter((p) => !p.post).map((p) => p.user)
  const warn = onToday && isAfterDueOnWeekday(data.day, data.due_at)
  const label = { fontSize: token.fontSizeSM }

  return (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={5} style={{ margin: 0 }}>
          {heading}
        </Title>
        <Text type="secondary">
          {t('daily.postedCount', { posted: data.posted, expected: data.expected })}
        </Text>
      </Flex>
      {isError && (
        <Alert type="warning" showIcon title={t('daily.refreshError')} action={reload} />
      )}
      {posts.length > 0 ? (
        <Row
          gutter={[16, 16]}
          role="list"
          aria-label={t('daily.listAria', { day: heading })}
        >
          {posts.map((post) => (
            <Col key={post.id} xs={24} lg={12} xxl={8} role="listitem" style={{ minWidth: 0 }}>
              <PostCard post={post} tz={data.tz} isMe={post.user.id === me?.id} />
            </Col>
          ))}
        </Row>
      ) : onToday ? (
        <Flex vertical gap={4}>
          <Text strong>{t('daily.noneToday')}</Text>
          <Text type="secondary">{t('daily.noneTodayHint')}</Text>
        </Flex>
      ) : (
        <Text strong>
          {t('daily.noneOnDay', { day: formatDayShort(data.day, data.today, language) })}
        </Text>
      )}
      {missing.length > 0 ? (
        <Card size="small" title={onToday ? t('daily.notPostedCard') : t('daily.noPostThatDay')}>
          <Flex wrap gap={8} style={{ minWidth: 0 }}>
            {missing.map((user) => (
              <Flex key={user.id} align="center" gap={8} style={{ minWidth: 0 }}>
                <UserAvatar name={user.name} color={user.avatar_color} size="small" />
                {/* Secondary, or warning text past the due time on a weekday; never "late". */}
                <Text type={warn ? 'warning' : 'secondary'} style={WRAP}>
                  <PersonLink user={user} style={{ color: 'inherit' }} />
                </Text>
                {user.id === me?.id && <Tag style={{ marginInlineEnd: 0 }}>{t('team.you')}</Tag>}
              </Flex>
            ))}
          </Flex>
        </Card>
      ) : (
        posts.length > 0 && (
          <Text type="secondary" style={label}>
            {t('daily.everyonePosted')}
          </Text>
        )
      )}
    </Flex>
  )
}
