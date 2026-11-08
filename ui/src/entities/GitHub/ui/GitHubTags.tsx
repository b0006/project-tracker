import type { ReactNode } from 'react'
import { Tag, Tooltip } from 'antd'
import {
  CheckCircleOutlined,
  CheckOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  EyeOutlined,
  LinkOutlined,
  MergeOutlined,
  PullRequestOutlined,
  RollbackOutlined,
} from '@ant-design/icons'
import type { CiState, PrState, ReviewState } from '../model/types'

// GitHub tags (UI-SPEC "Color", Interaction Contract 9): always outlined, always icon + word, so
// they never read as a (filled) ticket status tag and color is never the only cue. Every tag has
// an aria-label with the full meaning.

interface GhTagProps {
  color?: string
  icon?: ReactNode
  label: string
  compact?: boolean
  children: ReactNode
}

const GhTag = ({ color, icon, label, compact, children }: GhTagProps) => (
  <Tag
    variant="outlined"
    color={color}
    icon={icon}
    aria-label={label}
    style={compact ? { marginInlineEnd: 0 } : undefined}
  >
    {children}
  </Tag>
)

interface PrStateTagProps {
  state: PrState | 'draft'
  draft?: boolean
  /** The base branch of a PR merged somewhere other than the default branch (`develop`). */
  mergedInto?: string | null
  /** The default branch, for the "not main" tooltip of a merge elsewhere. */
  defaultBranch?: string | null
  /** Drops the word "PR" for dense rows. */
  compact?: boolean
}

export const PrStateTag = ({
  state,
  draft = false,
  mergedInto,
  defaultBranch,
  compact,
}: PrStateTagProps) => {
  if (state === 'draft' || (state === 'open' && draft)) {
    return (
      <GhTag icon={<EditOutlined />} label="Pull request: draft" compact={compact}>
        {compact ? 'Draft' : 'Draft PR'}
      </GhTag>
    )
  }
  if (state === 'open') {
    return (
      <GhTag color="green" icon={<PullRequestOutlined />} label="Pull request: open" compact={compact}>
        {compact ? 'Open' : 'PR open'}
      </GhTag>
    )
  }
  if (state === 'merged') {
    if (mergedInto) {
      const target = defaultBranch || 'the default branch'
      return (
        <Tooltip title={`Merged into ${mergedInto}, not ${target}, so the ticket stays in review.`}>
          <span>
            <GhTag
              color="purple"
              icon={<MergeOutlined />}
              label={`Pull request: merged into ${mergedInto}`}
              compact={compact}
            >
              {`Merged into ${mergedInto}`}
            </GhTag>
          </span>
        </Tooltip>
      )
    }
    return (
      <GhTag color="purple" icon={<MergeOutlined />} label="Pull request: merged" compact={compact}>
        Merged
      </GhTag>
    )
  }
  if (state === 'closed') {
    return (
      <GhTag
        color="red"
        icon={<CloseCircleOutlined />}
        label="Pull request: closed without merging"
        compact={compact}
      >
        Closed
      </GhTag>
    )
  }
  // `unknown`: GitHub never told the tracker the state (a manual link before its first fetch).
  return (
    <GhTag icon={<PullRequestOutlined />} label="Pull request: state not known yet" compact={compact}>
      PR
    </GhTag>
  )
}

const REVIEW: Record<Exclude<ReviewState, 'none'>, { color?: string; icon: ReactNode; text: string }> = {
  review_required: { icon: <EyeOutlined />, text: 'Review needed' },
  approved: { color: 'success', icon: <CheckOutlined />, text: 'Approved' },
  changes_requested: {
    color: 'warning',
    icon: <ExclamationCircleOutlined />,
    text: 'Changes requested',
  },
}

/** `none` renders nothing. */
export const ReviewTag = ({ state, compact }: { state: ReviewState; compact?: boolean }) => {
  if (state === 'none') return null
  const r = REVIEW[state]
  return (
    <GhTag color={r.color} icon={r.icon} label={`Review: ${r.text.toLowerCase()}`} compact={compact}>
      {r.text}
    </GhTag>
  )
}

const CI: Record<Exclude<CiState, 'none'>, { color?: string; icon: ReactNode; text: string }> = {
  pending: { icon: <ClockCircleOutlined />, text: 'CI running' },
  success: { color: 'success', icon: <CheckCircleOutlined />, text: 'CI passed' },
  failure: { color: 'error', icon: <CloseCircleOutlined />, text: 'CI failing' },
}

/** `none` renders nothing. */
export const CiTag = ({ state, compact }: { state: CiState; compact?: boolean }) => {
  if (state === 'none') return null
  const c = CI[state]
  return (
    <GhTag color={c.color} icon={c.icon} label={c.text} compact={compact}>
      {c.text}
    </GhTag>
  )
}

interface LinkedOnlyTagProps {
  ticketKey: string
  /** A linked-only branch is mentioned in its commits, a PR in its description or commits. */
  kind?: 'pr' | 'branch'
}

export const LinkedOnlyTag = ({ ticketKey, kind = 'pr' }: LinkedOnlyTagProps) => {
  const title =
    kind === 'pr'
      ? `${ticketKey} is only mentioned in this PR's description or commits, so it doesn't move the ticket. Put ${ticketKey} in the branch name or the PR title to let it move the ticket.`
      : `${ticketKey} is only mentioned in this branch's commits, so it doesn't move the ticket. Put ${ticketKey} in the branch name to let it move the ticket.`
  return (
    <Tooltip title={title}>
      <span>
        <GhTag icon={<LinkOutlined />} label="Linked only: doesn't move the ticket">
          Linked only
        </GhTag>
      </span>
    </Tooltip>
  )
}

export const RevertTag = () => (
  <Tooltip title="This PR reverts earlier work. It's linked and flagged here, but it never moves the ticket.">
    <span>
      <GhTag color="orange" icon={<RollbackOutlined />} label="Revert: never moves the ticket">
        Revert
      </GhTag>
    </span>
  </Tooltip>
)
