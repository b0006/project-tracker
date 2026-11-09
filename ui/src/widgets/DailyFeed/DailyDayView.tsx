import { useId } from 'react'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { Card, Col, Flex, Row, Skeleton, Tag, Typography, theme } from 'antd'
import {
  DailyPostBody,
  formatTeamTime,
  useGetDailyDayQuery,
  type DailyPost,
  type DailyUser,
} from '@/entities/Daily'
import { selectUser } from '@/entities/User'
import { getRouteDaily } from '@/shared/const/router'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Title, Text } = Typography

interface Props {
  /** The server day (`YYYY-MM-DD`) to show; absent: the team's today. */
  day?: string
}

const WRAP = { minWidth: 0, overflowWrap: 'anywhere' } as const

/** `Today`, `Yesterday` or `Tue, Nov 10` (plus the year when it differs), for the day heading. */
const dayHeading = (day: string, today: string) => {
  const label = formatTeamDay(day, today)
  return label.charAt(0).toUpperCase() + label.slice(1)
}

/** `Posted 10:42, edited 11:05` when the post was edited (instants compared, not strings). */
const editedTitle = (post: DailyPost, tz: string) => {
  const posted = new Date(post.posted_at).getTime()
  const updated = new Date(post.updated_at).getTime()
  if (Number.isNaN(posted) || Number.isNaN(updated) || posted === updated) return undefined
  return `Posted ${formatTeamTime(post.posted_at, tz)}, edited ${formatTeamTime(post.updated_at, tz)}`
}

const PersonLink = ({ user, id }: { user: DailyUser; id?: string }) => (
  <Link id={id} to={getRouteDaily({ user: user.id })} style={WRAP}>
    {user.name}
  </Link>
)

const PostCard = ({ post, tz, isMe }: { post: DailyPost; tz: string; isMe: boolean }) => {
  const { token } = theme.useToken()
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
              {isMe && <Tag style={{ marginInlineEnd: 0 }}>You</Tag>}
            </Flex>
            <Text
              type="secondary"
              title={editedTitle(post, tz)}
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
 * team's; nobody gets a per-person count, streak or "late" word.
 */
export const DailyDayView = ({ day }: Props) => {
  const me = useSelector(selectUser)
  // Teammates post over MCP too, so the day refetches on focus, reconnect and every visit.
  const { currentData: data } = useGetDailyDayQuery(
    { day },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )

  if (!data) {
    return (
      <Flex vertical gap={16}>
        <Skeleton active avatar paragraph={{ rows: 3 }} />
        <Skeleton active avatar paragraph={{ rows: 3 }} />
      </Flex>
    )
  }

  const heading = dayHeading(data.day, data.today)
  const posts = data.people.flatMap((p) => (p.post ? [p.post] : []))
  const missing = data.people.filter((p) => !p.post).map((p) => p.user)

  return (
    <Flex vertical gap={16} style={{ minWidth: 0 }}>
      <Flex align="baseline" gap={8} wrap>
        <Title level={5} style={{ margin: 0 }}>
          {heading}
        </Title>
        <Text type="secondary">
          {data.posted} of {data.expected} posted
        </Text>
      </Flex>
      {posts.length > 0 && (
        <Row gutter={[16, 16]} role="list" aria-label={`Dailies for ${heading}`}>
          {posts.map((post) => (
            <Col key={post.id} xs={24} lg={12} xxl={8} role="listitem" style={{ minWidth: 0 }}>
              <PostCard post={post} tz={data.tz} isMe={post.user.id === me?.id} />
            </Col>
          ))}
        </Row>
      )}
      {missing.length > 0 && (
        <Card size="small" title="Not posted yet">
          <Flex wrap gap={8} style={{ minWidth: 0 }}>
            {missing.map((user) => (
              <Flex key={user.id} align="center" gap={8} style={{ minWidth: 0 }}>
                <UserAvatar name={user.name} color={user.avatar_color} size="small" />
                <PersonLink user={user} />
                {user.id === me?.id && <Tag style={{ marginInlineEnd: 0 }}>You</Tag>}
              </Flex>
            ))}
          </Flex>
        </Card>
      )}
    </Flex>
  )
}
