import type { CSSProperties, ReactNode } from 'react'
import { Tag, theme, Typography } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  StopOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { useLanguageContext } from '@/shared/lib/language'
import { tzStatusWord } from '../lib/statusWord'

const { Text } = Typography

// A code never breaks mid-token, and in a flex row it is never the element that shrinks: the
// neighbours wrap instead (the TicketKey rule, G-02-13; UI-SPEC U29).
const CODE_STYLE: CSSProperties = { whiteSpace: 'nowrap', flex: 'none' }

/** A ТЗ code as a `Text code` chip; with `to` the chip is a router link (the Uncovered rows). */
export const TzCode = ({ code, to }: { code: string; to?: string }) =>
  to ? (
    <Link to={to} style={CODE_STYLE}>
      <Text code>{code}</Text>
    </Link>
  ) : (
    <Text code style={CODE_STYLE}>
      {code}
    </Text>
  )

const STATUS_LOOK: Record<string, { color?: string; icon: ReactNode; secondary?: boolean }> = {
  NOT_STARTED: { icon: <ClockCircleOutlined aria-hidden /> },
  // Static: the icon never spins (UI-SPEC accessibility notes, no new animation).
  IN_PROGRESS: { color: 'gold', icon: <SyncOutlined aria-hidden /> },
  DONE: { color: 'success', icon: <CheckCircleOutlined aria-hidden /> },
  // The lead's call, not an alarm: neutral with a secondary word, never red.
  DROPPED: { icon: <StopOutlined aria-hidden />, secondary: true },
}

/**
 * Outlined, icon + word (UI-SPEC Color), so a ТЗ status never reads as a filled ticket status tag
 * and color is never the only cue. An unknown status shows its raw value on the neutral look.
 */
export const TzStatusTag = ({ status }: { status: string }) => {
  const { token } = theme.useToken()
  const { language } = useLanguageContext()
  const look = STATUS_LOOK[status] ?? STATUS_LOOK.NOT_STARTED
  return (
    <Tag
      variant="outlined"
      color={look.color}
      icon={look.icon}
      style={{
        marginInlineEnd: 0,
        flex: 'none',
        color: look.secondary ? token.colorTextSecondary : undefined,
      }}
    >
      {tzStatusWord(status, language)}
    </Tag>
  )
}

interface BarProps {
  done: number
  inProgress: number
  notStarted: number
  /** `Section {code}` or `All items`: the start of the bar's accessible name. */
  label: string
}

/**
 * The stacked status bar (UI-SPEC Contract 3, U7): a rail with one segment per non-zero count,
 * Done then In progress, each growing by its count; Not started is the rail left uncovered. It
 * draws shares only (the % beside it is always the server's) and nothing at all when every count
 * is zero (the row says why). Dropped items are not in the bar.
 */
export const TzStatusBar = ({ done, inProgress, notStarted, label }: BarProps) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  if (done + inProgress + notStarted === 0) return null
  const segment = (count: number, name: string, color: string) =>
    count > 0 ? (
      <div
        data-segment={name}
        style={{ flexGrow: count, flexShrink: 0, flexBasis: 0, background: color }}
      />
    ) : null
  return (
    <div
      role="img"
      aria-label={t('tz.barAria', { label, done, inProgress, notStarted })}
      style={{
        display: 'flex',
        height: 8,
        borderRadius: 4,
        overflow: 'hidden',
        background: token.colorFillSecondary,
      }}
    >
      {segment(done, 'done', token.colorSuccess)}
      {segment(inProgress, 'in-progress', token.colorWarning)}
      {notStarted > 0 ? (
        <div style={{ flexGrow: notStarted, flexShrink: 0, flexBasis: 0 }} />
      ) : null}
    </div>
  )
}
