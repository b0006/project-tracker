import { Tag, Tooltip } from 'antd'
import { CarryOutOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import { blockerDayLabel, relativeDay } from '../../lib/stuckReasons'

interface Props {
  /** Who named the ticket as a blocker (`daily_blocker.user_name`). */
  name: string
  /** The daily's team day (`daily_blocker.day`, `YYYY-MM-DD`). */
  day: string
  /** The server's team day (`today` on team status and My work), for `today` / `yesterday`. */
  today?: string
}

/**
 * `Daily blocker` on a ticket row (D-14, UI-SPEC U30): volcano outlined like `StuckTag` (both are
 * stuck reasons) with `CarryOutOutlined`, the daily's icon. It says who named the ticket and when;
 * it changes nothing on the ticket. Not focusable, so the tooltip's meaning is the aria-label too,
 * on role="img" (UI2-WR-04); the icon is decorative. The name renders as React text only.
 */
export const DailyBlockerTag = ({ name, day, today }: Props) => {
  const { t, language } = useLanguageContext()
  const when = blockerDayLabel(day, today, language)
  const relative = relativeDay(day, today) != null
  const meaning = relative
    ? t('team.blockerRelative', { name, when })
    : t('team.blockerOn', { name, when })
  return (
    <Tooltip title={`${meaning}.`}>
      <Tag
        color="volcano"
        variant="outlined"
        icon={<CarryOutOutlined aria-hidden />}
        role="img"
        aria-label={meaning}
        style={{ marginInlineEnd: 0 }}
      >
        {t('team.dailyBlocker')}
      </Tag>
    </Tooltip>
  )
}
