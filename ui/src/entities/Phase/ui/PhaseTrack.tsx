import type { ReactNode } from 'react'
import { Flex, Tag, theme, Typography } from 'antd'
import {
  CalendarOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  ExclamationCircleOutlined,
  MinusCircleOutlined,
  WarningOutlined,
} from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import type { PhaseRow } from '../model/types'
import { formatPhaseDates, trackWord } from '../lib/track'

const { Text } = Typography

// Icon + word + colour: the state never rests on colour alone.
const LOOK: Record<string, { color?: string; icon: ReactNode }> = {
  no_dates: { icon: <MinusCircleOutlined aria-hidden /> },
  upcoming: { icon: <ClockCircleOutlined aria-hidden /> },
  on_track: { color: 'success', icon: <CheckCircleOutlined aria-hidden /> },
  behind: { color: 'warning', icon: <WarningOutlined aria-hidden /> },
  overdue: { color: 'error', icon: <ExclamationCircleOutlined aria-hidden /> },
  done: { color: 'success', icon: <CheckCircleOutlined aria-hidden /> },
}

/** The on-track state as a tag (ADR 0031): the server's `track.state`, named in one place. */
export const PhaseTrackTag = ({ state }: { state: string }) => {
  const { language } = useLanguageContext()
  const look = LOOK[state] ?? LOOK.no_dates
  return (
    <Tag
      color={look.color}
      icon={look.icon}
      data-track={state}
      style={{ marginInlineEnd: 0, flex: 'none' }}
    >
      {trackWord(state, language)}
    </Tag>
  )
}

/** `Nov 9 – Nov 20` with a calendar icon, or nothing for a phase without dates. */
export const PhaseDates = ({ phase }: { phase: Pick<PhaseRow, 'start_date' | 'due_date'> }) => {
  const { token } = theme.useToken()
  if (!phase.start_date || !phase.due_date) return null
  const small = { fontSize: token.fontSizeSM }
  return (
    <Flex component="span" align="baseline" gap={4} style={{ flex: 'none' }}>
      <CalendarOutlined aria-hidden style={{ ...small, color: token.colorTextSecondary }} />
      <Text type="secondary" style={{ ...small, whiteSpace: 'nowrap' }}>
        {formatPhaseDates(phase.start_date, phase.due_date)}
      </Text>
    </Flex>
  )
}
