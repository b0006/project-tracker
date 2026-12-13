import { Tag, Tooltip } from 'antd'
import { WarningOutlined } from '@ant-design/icons'
import { plural } from '@/shared/lib/plural'
import { useLanguageContext } from '@/shared/lib/language'
import type { Language } from '@/shared/const/languages'

/** `2 tickets` / `1 ticket` in English, the Russian three forms in `ru` (the one rule lives in `shared/lib/plural`). */
const ticketsWord = (count: number, language: Language): string =>
  plural(count, 'ticket', undefined, { ru: ['тикет', 'тикета', 'тикетов'], language })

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
  const { t, language } = useLanguageContext()
  const meaning = t('wip.overWipMeaning', { tickets: ticketsWord(count, language), limit })
  return (
    <Tooltip title={meaning}>
      <Tag
        color="error"
        variant="outlined"
        icon={<WarningOutlined aria-hidden />}
        role="img"
        aria-label={t('wip.overWipLabel', { meaning })}
        style={{ marginInlineEnd: 0 }}
      >
        {t('wip.overWipTag', { count, limit })}
      </Tag>
    </Tooltip>
  )
}
