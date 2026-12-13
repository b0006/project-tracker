import { Flex, Progress, theme, Typography } from 'antd'
import { progressFill } from '@/shared/lib/progressFill'
import { counted } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import type { PhaseProgress as PhaseProgressData } from '../model/types'
import { OPEN_TICKET_FORMS } from '../lib/countForms'

const { Text } = Typography

interface Props {
  num: string
  progress: Pick<PhaseProgressData, 'done' | 'total' | 'open_tickets'>
  /** The detail page adds ` · {n} open tickets` after the count (UI-SPEC "Progress"). */
  showOpen?: boolean
  /** Caps the bar (the overview row uses 320px, UI-SPEC Contract 2); the detail page is full width. */
  maxWidth?: number
}

/**
 * A phase's ticket progress (D-06): a green bar plus `{done} / {total} done`, never a percentage
 * (the fill comes from `progressFill`, the one place it is computed). WONTFIX is out of both
 * numbers on the server. With no ticket at all: `No tickets yet` and no bar.
 */
export const PhaseProgress = ({ num, progress, showOpen = false, maxWidth }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const { done, total, open_tickets: open } = progress
  const small = { fontSize: token.fontSizeSM }
  if (total === 0) {
    return (
      <Text type="secondary" style={small}>
        {t('phase.noTicketsYet')}
      </Text>
    )
  }
  return (
    <Flex align="center" gap={8} style={{ maxWidth, minWidth: 0 }}>
      <Progress
        type="line"
        size="small"
        {...progressFill(done, total)}
        showInfo={false}
        strokeColor={token.colorSuccess}
        aria-label={t('phase.progressAria', { num })}
        // AntD sets aria-valuenow to the fill percent; say the count instead (UI2-WR-05).
        aria-valuetext={t('phase.progressValue', { done, total })}
        style={{ flex: '1 1 80px', minWidth: 80, margin: 0 }}
      />
      <Text type="secondary" style={{ ...small, flex: 'none' }}>
        {t('phase.progressDone', { done, total })}
        {showOpen && open > 0 ? ` · ${counted(open, language, OPEN_TICKET_FORMS)}` : null}
      </Text>
    </Flex>
  )
}
