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

// Doc tags (UI-SPEC "Color", "New semantic presets"): outlined, an icon and a word, so color is
// never the only cue; the icons are aria-hidden and the word carries the meaning.

const STATUS: Record<string, { color?: string; icon: ReactNode; word: string }> = {
  proposed: { color: 'warning', icon: <ClockCircleOutlined aria-hidden />, word: 'Proposed' },
  accepted: { color: 'success', icon: <CheckCircleOutlined aria-hidden />, word: 'Accepted' },
  superseded: { icon: <StopOutlined aria-hidden />, word: 'Superseded' },
}

interface StatusProps {
  /** `proposed` | `accepted` | `superseded`; anything else renders nothing. */
  status: string | null | undefined
}

/** An ADR's status (D-14): warning Proposed, success Accepted, neutral Superseded. */
export const DocStatusTag = ({ status }: StatusProps) => {
  const preset = status && Object.hasOwn(STATUS, status) ? STATUS[status] : undefined
  if (!preset) return null
  return (
    <Tag variant="outlined" color={preset.color} icon={preset.icon} style={{ marginInlineEnd: 0 }}>
      {preset.word}
    </Tag>
  )
}

export const REPO_TAG_TOOLTIP =
  'This page is synced from the repo on every release. Change it with a pull request.'

/** A repo page (D-01): its tooltip says how it changes. Focusable, so the tooltip opens on focus. */
export const RepoTag = () => (
  <Tooltip title={REPO_TAG_TOOLTIP} trigger={['hover', 'focus']}>
    <span tabIndex={0} style={{ display: 'inline-flex' }}>
      <Tag variant="outlined" icon={<GithubOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
        Maintained in the repo
      </Tag>
    </span>
  </Tooltip>
)

export const GENERATED_TAG_TOOLTIP =
  "This page is generated from the product's schema.prisma. Change the schema in its repository; the tracker refreshes this page."

/** A generated page (Phase 11, D-03): no one edits it here; its tooltip says where it comes from.
 * Focusable, so the tooltip opens on focus. */
export const GeneratedTag = () => (
  <Tooltip title={GENERATED_TAG_TOOLTIP} trigger={['hover', 'focus']}>
    <span tabIndex={0} style={{ display: 'inline-flex' }}>
      <Tag variant="outlined" icon={<DatabaseOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
        Generated
      </Tag>
    </span>
  </Tooltip>
)

/**
 * A lead-only team page (D-19). Rendered from a row's `visibility === 'lead'`, which the server
 * never sends to a member, so members never see it; nothing relies on hiding it in the client.
 */
export const LeadOnlyTag = () => (
  <Tag variant="outlined" icon={<LockOutlined aria-hidden />} style={{ marginInlineEnd: 0 }}>
    Lead only
  </Tag>
)
