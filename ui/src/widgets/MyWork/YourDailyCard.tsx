import { Alert, Button, Card, Flex, Skeleton, Typography, theme } from 'antd'
import { CheckCircleFilled } from '@ant-design/icons'
import { Link, useNavigate } from 'react-router-dom'
import {
  DailyPostBody,
  formatTeamTime,
  isAfterDueOnWeekday,
  isPastDue,
  useGetMyDailyQuery,
  useMinuteClock,
} from '@/entities/Daily'
import { getRouteDaily } from '@/shared/const/router'

const { Text } = Typography

const WRAP = { minWidth: 0, overflowWrap: 'anywhere' } as const

/**
 * "Your daily" on My work (D-13; UI-SPEC §9, U27, U28): today's own daily from `GET /daily/me`,
 * with its own loading and error so the rest of My work never waits on it. Not posted: one
 * sentence with the due time in team time ("Not posted yet · due 13:00" past it, in warning text
 * only on a weekday, D-11; never "late") and a **default** Post today's daily button to `/daily` (My report keeps the page's one
 * primary, U8). Posted: `CheckCircleFilled` Posted 10:42, the post in full (no clamp, U28)
 * through `DailyPostBody` (sanitised Markdown), and the link to edit it on the Daily page; the
 * card itself edits nothing.
 */
export const YourDailyCard = () => {
  const { token } = theme.useToken()
  const navigate = useNavigate()
  // Coming back to My work asks again: the daily may have been posted over MCP meanwhile.
  const { currentData: data, isError, isFetching, refetch } = useGetMyDailyQuery(undefined, {
    refetchOnMountOrArgChange: true,
    refetchOnFocus: true,
  })
  // The form's clock: the due line turns at the due time on a page left open (no refetch).
  const now = useMinuteClock()

  let body
  if (!data) {
    body = isError ? (
      <Alert
        type="error"
        showIcon
        title="Couldn't load your daily."
        action={
          <Button loading={isFetching} onClick={() => void refetch()}>
            Reload your daily
          </Button>
        }
      />
    ) : (
      <Skeleton active paragraph={{ rows: 2 }} />
    )
  } else if (!data.post) {
    const due = formatTeamTime(data.due_at, data.tz)
    // The form's rule (UI-SPEC "Not posted"): "Due 13:00." before the due time, then "Not posted
    // yet · due 13:00", in warning text only on a weekday, secondary otherwise; never "late".
    const at = new Date(now)
    const pastDue = isPastDue(data.due_at, at)
    const warn = isAfterDueOnWeekday(data.day, data.due_at, at)
    body = (
      <Flex vertical gap={8} align="flex-start">
        <Text>
          {"You haven't posted today's daily."}{' '}
          <Text type={warn ? 'warning' : 'secondary'}>
            {pastDue ? `Not posted yet · due ${due}` : `Due ${due}.`}
          </Text>
        </Text>
        <Button onClick={() => navigate(getRouteDaily())}>{"Post today's daily"}</Button>
      </Flex>
    )
  } else {
    body = (
      <Flex vertical gap={16} style={WRAP}>
        <Text>
          <CheckCircleFilled style={{ color: token.colorSuccess }} aria-hidden /> Posted{' '}
          {formatTeamTime(data.post.posted_at, data.tz)}
        </Text>
        <DailyPostBody post={data.post} />
        <Link to={getRouteDaily()}>Edit on the Daily page</Link>
      </Flex>
    )
  }

  return <Card title="Your daily">{body}</Card>
}
