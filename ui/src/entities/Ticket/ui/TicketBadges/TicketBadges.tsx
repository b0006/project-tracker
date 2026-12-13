import { Space, Tag, Tooltip } from 'antd'
import { PlusCircleOutlined, RetweetOutlined } from '@ant-design/icons'
import { counted } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  /** The ticket's badge fields; both the hand-written `Ticket` and the generated response fit. */
  ticket: {
    added_mid_cycle?: boolean | null
    carry_count?: number | null
    cycle_key?: string | null
  }
}

/** `time`/`times` in the carried-over aria line; the Russian 1 / 2-4 / 5+ forms. */
const TIME_FORMS = { one: 'time', ruOne: 'раз', ruFew: 'раза', ruMany: 'раз' }

/**
 * The Mid-cycle and Carried ×N badges (CYC-04, CYC-06; UI-SPEC "Badges", D-16, D-27). Outlined
 * cyan / magenta presets that no status, priority or type uses, each with an icon, text and an
 * aria-label, so colour is never the only cue. Renders nothing when neither applies, so a board
 * card without badges keeps its height.
 */
export const TicketBadges = ({ ticket }: Props) => {
  const { language, t } = useLanguageContext()
  const mid = ticket.added_mid_cycle === true
  const carried = ticket.carry_count ?? 0
  if (!mid && carried < 1) return null

  return (
    <Space size={4} wrap>
      {mid && (
        <Tooltip
          title={
            ticket.cycle_key
              ? t('ticket.midCycleTip', { cycle: ticket.cycle_key })
              : t('ticket.midCycleTipThis')
          }
        >
          <Tag
            color="cyan"
            variant="outlined"
            icon={<PlusCircleOutlined />}
            aria-label={t('ticket.midCycleAria')}
            style={{ marginInlineEnd: 0 }}
          >
            {t('ticket.midCycle')}
          </Tag>
        </Tooltip>
      )}
      {carried >= 1 && (
        <Tooltip
          title={
            carried === 1
              ? t('ticket.carriedTipOne')
              : t('ticket.carriedTipMany', { count: carried })
          }
        >
          <Tag
            color="magenta"
            variant="outlined"
            icon={<RetweetOutlined />}
            aria-label={t('ticket.carriedAria', {
              times: counted(carried, language, TIME_FORMS),
            })}
            style={{ marginInlineEnd: 0 }}
          >
            {t('ticket.carried', { count: carried })}
          </Tag>
        </Tooltip>
      )}
    </Space>
  )
}
