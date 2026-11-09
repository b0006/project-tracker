import { Tag, Tooltip } from 'antd'
import { CarryOutOutlined } from '@ant-design/icons'

interface Props {
  /** Who named the ticket as a blocker (`daily_blocker.user_name`). */
  name: string
  /** `today` or `yesterday` (or `Tue, Nov 3` for a longer window), from `blockerDayLabel`. */
  when: string
}

/**
 * `Daily blocker` on a ticket row (D-14, UI-SPEC U30): volcano outlined like `StuckTag` (both are
 * stuck reasons) with `CarryOutOutlined`, the daily's icon. It says who named the ticket and when;
 * it changes nothing on the ticket. Not focusable, so the tooltip's meaning is the aria-label too,
 * on role="img" (UI2-WR-04); the icon is decorative. The name renders as React text only.
 */
export const DailyBlockerTag = ({ name, when }: Props) => {
  const relative = when === 'today' || when === 'yesterday'
  const meaning = `Named as a blocker in ${name}'s daily ${relative ? when : `on ${when}`}`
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
        Daily blocker
      </Tag>
    </Tooltip>
  )
}
