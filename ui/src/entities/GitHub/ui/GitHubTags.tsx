import {
  cloneElement,
  isValidElement,
  type ComponentProps,
  type CSSProperties,
  type ReactElement,
  type ReactNode,
} from 'react'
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
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'
import type { CiState, PrState, ReviewState } from '../model/types'

// GitHub tags (UI-SPEC "Color", Interaction Contract 9): always outlined, always icon + word, so
// they never read as a (filled) ticket status tag and color is never the only cue. Every tag
// carries its full meaning to assistive tech (ui1 WR-03). An AntD Tag is a role-less <span>, where
// ARIA 1.2 prohibits `aria-label` and screen readers often skip it, so the meaning is real text in
// a visually hidden span; the short visible word and the icon are `aria-hidden`, so it is read once.

const hideIcon = (icon: ReactNode) =>
  isValidElement(icon)
    ? cloneElement(icon as ReactElement<{ 'aria-hidden'?: boolean }>, { 'aria-hidden': true })
    : icon

interface GhTagProps {
  color?: string
  icon?: ReactNode
  /** What a screen reader reads instead of the visible word. */
  label: string
  compact?: boolean
  /** One-line ellipsis inside the parent's width, for a tag that carries a branch name. */
  truncate?: boolean
  children: ReactNode
}

// A Tag is an inline-block with `white-space: nowrap`: capped at its parent's width and clipped,
// its inline text ends in an ellipsis instead of pushing the row past a 320 px card (ui2 WR-05).
const TRUNCATE: CSSProperties = {
  maxWidth: '100%',
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  verticalAlign: 'top',
}

export const GhTag = ({ color, icon, label, compact, truncate, children }: GhTagProps) => (
  <Tag
    variant="outlined"
    color={color}
    icon={hideIcon(icon)}
    style={
      compact || truncate
        ? { ...(compact ? { marginInlineEnd: 0 } : {}), ...(truncate ? TRUNCATE : {}) }
        : undefined
    }
  >
    <span aria-hidden="true">{children}</span>
    <VisuallyHidden>{label}</VisuallyHidden>
  </Tag>
)

/**
 * The tooltip's focus target. It takes the Trigger's ref and handlers, but not the
 * `aria-describedby` that `@rc-component/tooltip` adds while the tooltip is open: the sentence is
 * already in the tag's hidden text, so a description would read it a second time on focus
 * (R2 ui WR-02). The tooltip stays visual only.
 */
const FocusTarget = (props: ComponentProps<'span'>) => {
  const rest = { ...props }
  delete rest['aria-describedby']
  return <span {...rest} />
}

/**
 * A tag whose tooltip explains it. The wrapper is focusable and the tooltip also opens on focus, so
 * sighted keyboard users see the sentence too. The sentence is read from the tag's hidden text, in
 * browse mode and on focus alike, and only from there. Only for non-draggable surfaces (the
 * Development panel). Esc hides it without moving focus or the pointer (WCAG 1.4.13): AntD's
 * trigger closes the topmost open popup on Esc. Keep that if `open` is ever controlled here; the
 * tests pin it.
 */
const Explained = ({ title, children }: { title: string; children: ReactNode }) => (
  <Tooltip title={title} trigger={['hover', 'focus']}>
    {/* inline-flex + maxWidth: a truncating tag inside resolves its 100% against the row. */}
    <FocusTarget tabIndex={0} style={{ display: 'inline-flex', maxWidth: '100%' }}>
      {children}
    </FocusTarget>
  </Tooltip>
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
      const why = `Merged into ${mergedInto}, not ${target}, so the ticket stays in review.`
      return (
        <Explained title={why}>
          <GhTag
            color="purple"
            icon={<MergeOutlined />}
            label={`Pull request: merged into ${mergedInto}, not ${target}, so the ticket stays in review.`}
            compact={compact}
            truncate
          >
            {`Merged into ${mergedInto}`}
          </GhTag>
        </Explained>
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

/** `none` renders nothing, and so does a state this build doesn't know (a newer server). */
export const ReviewTag = ({ state, compact }: { state: ReviewState; compact?: boolean }) => {
  if (state === 'none') return null
  const r = REVIEW[state] as (typeof REVIEW)[keyof typeof REVIEW] | undefined
  if (!r) return null
  return (
    <GhTag color={r.color} icon={r.icon} label={`Review: ${r.text.toLowerCase()}`} compact={compact}>
      {r.text}
    </GhTag>
  )
}

const CI: Record<
  Exclude<CiState, 'none'>,
  { color?: string; icon: ReactNode; text: string; word: string }
> = {
  pending: { icon: <ClockCircleOutlined />, text: 'CI running', word: 'running' },
  success: { color: 'success', icon: <CheckCircleOutlined />, text: 'CI passed', word: 'passed' },
  failure: { color: 'error', icon: <CloseCircleOutlined />, text: 'CI failing', word: 'failing' },
}

/** `none` renders nothing, and so does a state this build doesn't know (a newer server). */
export const CiTag = ({ state, compact }: { state: CiState; compact?: boolean }) => {
  if (state === 'none') return null
  const c = CI[state] as (typeof CI)[keyof typeof CI] | undefined
  if (!c) return null
  return (
    <GhTag color={c.color} icon={c.icon} label={`CI checks: ${c.word}`} compact={compact}>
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
    <Explained title={title}>
      <GhTag icon={<LinkOutlined />} label={`Linked only. ${title}`}>
        Linked only
      </GhTag>
    </Explained>
  )
}

const REVERT_WHY =
  "This PR reverts earlier work. It's linked and flagged here, but it never moves the ticket."

export const RevertTag = () => (
  <Explained title={REVERT_WHY}>
    <GhTag color="orange" icon={<RollbackOutlined />} label={`Revert. ${REVERT_WHY}`}>
      Revert
    </GhTag>
  </Explained>
)
