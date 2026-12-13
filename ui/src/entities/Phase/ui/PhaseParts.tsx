import type { ReactNode } from 'react'
import { Tag, theme, Typography } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  StarFilled,
  SyncOutlined,
} from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { useLanguageContext } from '@/shared/lib/language'
import type { PhaseRow } from '../model/types'
import { phaseStatusWord } from '../lib/statusWord'
import './PhaseParts.css'

const { Text } = Typography

/**
 * The fixed-width number chip, so every title in a list starts at the same x (UI-SPEC U4).
 * `decorative` hides it from screen readers where the row's link already names the number.
 */
export const PhaseNum = ({ num, decorative = false }: { num: string; decorative?: boolean }) => (
  <Text
    code
    aria-hidden={decorative || undefined}
    style={{ minWidth: 56, textAlign: 'center', flex: 'none', display: 'inline-block' }}
  >
    {num}
  </Text>
)

const STATUS_LOOK: Record<string, { color?: string; icon: ReactNode }> = {
  TODO: { icon: <ClockCircleOutlined aria-hidden /> },
  // Static: the icon never spins (UI-SPEC accessibility notes, no new animation).
  IN_PROGRESS: { color: 'gold', icon: <SyncOutlined aria-hidden /> },
  DONE: { color: 'success', icon: <CheckCircleOutlined aria-hidden /> },
}

/** Outlined, icon + word, so a phase status never reads as a filled ticket status tag (U1). */
export const PhaseStatusTag = ({ status }: { status: string }) => {
  const { language } = useLanguageContext()
  const look = STATUS_LOOK[status] ?? STATUS_LOOK.TODO
  return (
    <Tag
      variant="outlined"
      color={look.color}
      icon={look.icon}
      style={{ marginInlineEnd: 0, flex: 'none' }}
    >
      {phaseStatusWord(status, language)}
    </Tag>
  )
}

/** A note, not a state: an outlined tag with a star (imported title text is never rewritten). */
export const OptionalTag = () => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  return (
    <Tag
      variant="outlined"
      icon={<StarFilled aria-hidden style={{ color: token.colorWarning }} />}
      style={{ marginInlineEnd: 0, flex: 'none' }}
    >
      {t('phase.optional')}
    </Tag>
  )
}

type TitleParts = Pick<PhaseRow, 'num' | 'title' | 'theme' | 'scope'>

/**
 * A phase title as React text only (UI-SPEC "Untrusted text"). Numbered: the theme at 600 in
 * `colorText`, ' — ', the scope joined by ', ' in `colorTextSecondary` (U7: never 15 bold blue
 * titles). Backlog (no theme): the free title at 400. With `to`, the whole title is one router link
 * named `Phase {num}: {title}`, underlined on hover and focus.
 */
export const PhaseTitle = ({ phase, to }: { phase: TitleParts; to?: string }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const text =
    phase.theme !== null && phase.theme !== '' ? (
      <>
        <span style={{ fontWeight: 600, color: token.colorText }}>{phase.theme}</span>
        <span style={{ color: token.colorTextSecondary }}>
          {' — '}
          {phase.scope.join(', ')}
        </span>
      </>
    ) : (
      <span style={{ color: token.colorText }}>{phase.title}</span>
    )
  const style = { overflowWrap: 'anywhere' as const, minWidth: 0 }
  if (!to) return <span style={style}>{text}</span>
  return (
    <Link
      to={to}
      className="phase-title-link"
      aria-label={t('phase.titleAria', { num: phase.num, title: phase.title })}
      style={style}
    >
      {text}
    </Link>
  )
}
