import { Tag, Tooltip } from 'antd'
import { HourglassOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import { daysWord } from '../../lib/words'

interface Props {
  /** Team days since the ticket's last status change (`stuck_days` from the server). */
  days: number
}

/**
 * `Stuck · 5 days` on a ticket row (D-15, UI-SPEC Color "Stuck · N days", U14): outlined volcano,
 * a preset nothing else uses, so it reads neither as BLOCKED red nor HIGH orange. It flags the
 * ticket, never a person. Not focusable, so the tooltip's meaning is in the aria-label too; the
 * tag takes role="img" because screen readers ignore an aria-label on a plain span (UI2-WR-04).
 */
export const StuckTag = ({ days }: Props) => {
  const { t, language } = useLanguageContext()
  const span = daysWord(days, language)
  const meaning = t('team.noStatusChange', { days: span })
  return (
    <Tooltip title={`${meaning}.`}>
      <Tag
        color="volcano"
        variant="outlined"
        icon={<HourglassOutlined />}
        role="img"
        aria-label={meaning}
        style={{ marginInlineEnd: 0 }}
      >
        {t('team.stuckTag', { days: span })}
      </Tag>
    </Tooltip>
  )
}
