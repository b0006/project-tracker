import type { ReactNode } from 'react'
import { Tag, Tooltip } from 'antd'
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  DatabaseOutlined,
  GithubOutlined,
  LockOutlined,
  StopOutlined,
} from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'
import type { TranslationKey } from '@/shared/lib/i18n'

// Doc tags (UI-SPEC "Color", "New semantic presets"): outlined, an icon and a word, so color is
// never the only cue; the icons are aria-hidden and the word carries the meaning. The words are
// UI copy (`docs.*`); doc titles, paths and the `source` values stay verbatim.

const STATUS: Record<string, { color?: string; icon: ReactNode; key: TranslationKey }> = {
  proposed: { color: 'warning', icon: <ClockCircleOutlined aria-hidden />, key: 'docs.statusProposed' },
  accepted: { color: 'success', icon: <CheckCircleOutlined aria-hidden />, key: 'docs.statusAccepted' },
  superseded: { icon: <StopOutlined aria-hidden />, key: 'docs.statusSuperseded' },
}

interface StatusProps {
  /** `proposed` | `accepted` | `superseded`; anything else renders nothing. */
  status: string | null | undefined
}

/** An ADR's status (D-14): warning Proposed, success Accepted, neutral Superseded. */
export const DocStatusTag = ({ status }: StatusProps) => {
  const { t } = useLanguageContext()
  const preset = status && Object.hasOwn(STATUS, status) ? STATUS[status] : undefined
  if (!preset) return null
  return (
    <Tag variant="outlined" color={preset.color} icon={preset.icon} style={{ marginInlineEnd: 0 }}>
      {t(preset.key)}
    </Tag>
  )
}

/** A repo page (D-01): its tooltip says how it changes. Focusable, so the tooltip opens on focus. */
export const RepoTag = () => {
  const { t } = useLanguageContext()
  return (
    <Tooltip title={t('docs.repoTooltip')} trigger={['hover', 'focus']}>
      <span tabIndex={0} style={{ display: 'inline-flex' }}>
        <Tag variant="outlined" icon={<GithubOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
          {t('docs.repoTag')}
        </Tag>
      </span>
    </Tooltip>
  )
}

/** A generated page (Phase 11, D-03): no one edits it here; its tooltip says where it comes from.
 * Focusable, so the tooltip opens on focus. */
export const GeneratedTag = () => {
  const { t } = useLanguageContext()
  return (
    <Tooltip title={t('docs.generatedTooltip')} trigger={['hover', 'focus']}>
      <span tabIndex={0} style={{ display: 'inline-flex' }}>
        <Tag variant="outlined" icon={<DatabaseOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
          {t('docs.generatedTag')}
        </Tag>
      </span>
    </Tooltip>
  )
}

/**
 * A lead-only team page (D-19). Rendered from a row's `visibility === 'lead'`, which the server
 * never sends to a member, so members never see it; nothing relies on hiding it in the client.
 */
export const LeadOnlyTag = () => {
  const { t } = useLanguageContext()
  return (
    <Tag variant="outlined" icon={<LockOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
      {t('docs.leadOnlyTag')}
    </Tag>
  )
}
