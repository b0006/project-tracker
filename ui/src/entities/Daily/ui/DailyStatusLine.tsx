import { Typography, theme } from 'antd'
import { CheckCircleFilled } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import type { PersonDaily } from '@/shared/api'
import { getRouteDaily } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTeamTime, isAfterDueOnWeekday } from '../lib/teamTime'

const { Text } = Typography

interface Props {
  /** The person, for the link to their card on the day view (`/daily#daily-{id}`, 05.4-11). */
  userId: number
  /** The person's `daily` from team status: posted today or not, and when. */
  daily: PersonDaily
  /** The team's zone (`TeamStatus.daily.tz`): every daily time is shown in it (U12). */
  tz: string
  /** The server's team day (`TeamStatus.daily.day`): its weekday decides the warning. */
  day: string
  /** Today's due time as a UTC instant (`TeamStatus.daily.due_at`). */
  dueAt: string
}

/**
 * The Team card's daily line (D-13, UI-SPEC U11): `Daily · posted 10:42` with a
 * `CheckCircleFilled` in `colorSuccess` and "posted 10:42" linking to the person's post on the day
 * view, or `Daily · not posted yet`. The words are UI copy under `ru`/`en` (13-13); the time stays
 * team-time data. Not posted is secondary text before the due time and at the weekend, warning
 * text only after the due time on a weekday (D-11). A post after the due time is
 * simply posted, with no lateness label (U11), no count and no streak. 12px, and it wraps.
 */
export const DailyStatusLine = ({ userId, daily, tz, day, dueAt }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const base = { fontSize: token.fontSizeSM, overflowWrap: 'anywhere' } as const

  if (daily.posted && daily.posted_at) {
    return (
      <Text data-daily-line="posted" style={{ ...base, color: token.colorText }}>
        <CheckCircleFilled aria-hidden style={{ color: token.colorSuccess }} /> {t('nav.daily')} ·{' '}
        <Link to={`${getRouteDaily()}#daily-${userId}`}>
          {t('daily.postedLink', { time: formatTeamTime(daily.posted_at, tz) })}
        </Link>
      </Text>
    )
  }
  const warn = isAfterDueOnWeekday(day, dueAt)
  return (
    <Text
      data-daily-line="not-posted"
      style={{ ...base, color: warn ? token.colorWarningText : token.colorTextSecondary }}
    >
      {t('nav.daily')} · {t('daily.notPosted')}
    </Text>
  )
}
