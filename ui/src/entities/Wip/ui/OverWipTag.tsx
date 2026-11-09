import { Tag, Tooltip } from 'antd'
import { WarningOutlined } from '@ant-design/icons'
import { plural } from '@/shared/lib/plural'

interface Props {
  /** The person's tickets in progress or blocked (`TeamPerson.wip.count`, 05.4-05). */
  count: number
  /** Their effective limit, blocked allowance included (`TeamPerson.wip.limit`). */
  limit: number
}

/**
 * `Over WIP · 2/1` in a Team person card's name row (D-07 "small red tag", UI-SPEC U10): red
 * outlined with a warning icon, shown only while the person is over. It warns, never blocks:
 * the tooltip says taking more still works. Not focusable, so the meaning is the aria-label too,
 * on role="img" like `StuckTag` (UI2-WR-04); the icon is decorative.
 */
export const OverWipTag = ({ count, limit }: Props) => {
  const meaning = `${plural(count, 'ticket')} in progress or blocked; the limit is ${limit}. Taking more still works.`
  return (
    <Tooltip title={meaning}>
      <Tag
        color="error"
        variant="outlined"
        icon={<WarningOutlined aria-hidden />}
        role="img"
        aria-label={`Over WIP: ${meaning}`}
        style={{ marginInlineEnd: 0 }}
      >
        {`Over WIP · ${count}/${limit}`}
      </Tag>
    </Tooltip>
  )
}
