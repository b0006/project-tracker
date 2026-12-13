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
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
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

// The visible word and the screen-reader sentence per state; the branch names are interpolated
// verbatim into `mergedInto*`, so they never translate.
const STATE_KEYS: Record<
  Exclude<PrState, 'merged'> | 'draft',
  { visible: TranslationKey; visibleCompact: TranslationKey; aria: TranslationKey }
> = {
  draft: {
    visible: 'github.prStateDraft',
    visibleCompact: 'github.prStateDraftShort',
    aria: 'github.prWordDraft',
  },
  open: {
    visible: 'github.prStateOpen',
    visibleCompact: 'github.prStateOpenShort',
    aria: 'github.prWordOpen',
  },
  closed: {
    visible: 'github.prStateClosed',
    visibleCompact: 'github.prStateClosedShort',
    aria: 'github.prWordClosed',
  },
  unknown: {
    visible: 'github.prStateUnknownShort',
    visibleCompact: 'github.prStateUnknownShort',
    aria: 'github.prWordUnknown',
  },
}

export const PrStateTag = ({
  state,
  draft = false,
  mergedInto,
  defaultBranch,
  compact,
}: PrStateTagProps) => {
  const { t } = useLanguageContext()
  if (state === 'draft' || (state === 'open' && draft)) {
    const k = STATE_KEYS.draft
    return (
      <GhTag
        icon={<EditOutlined />}
        label={`${t('github.prWord')}: ${t(k.aria)}`}
        compact={compact}
      >
        {t(compact ? k.visibleCompact : k.visible)}
      </GhTag>
    )
  }
  if (state === 'open') {
    const k = STATE_KEYS.open
    return (
      <GhTag
        color="green"
        icon={<PullRequestOutlined />}
        label={`${t('github.prWord')}: ${t(k.aria)}`}
        compact={compact}
      >
        {t(compact ? k.visibleCompact : k.visible)}
      </GhTag>
    )
  }
  if (state === 'merged') {
    if (mergedInto) {
      const target = defaultBranch || t('github.mergedIntoDefault')
      const why = t('github.mergedIntoWhy', { branch: mergedInto, target })
      return (
        <Explained title={why}>
          <GhTag
            color="purple"
            icon={<MergeOutlined />}
            label={t('github.mergedIntoAria', { branch: mergedInto, target })}
            compact={compact}
            truncate
          >
            {t('github.mergedInto', { branch: mergedInto })}
          </GhTag>
        </Explained>
      )
    }
    return (
      <GhTag
        color="purple"
        icon={<MergeOutlined />}
        label={`${t('github.prWord')}: ${t('github.prWordMerged')}`}
        compact={compact}
      >
        {t('github.prStateMerged')}
      </GhTag>
    )
  }
  if (state === 'closed') {
    return (
      <GhTag
        color="red"
        icon={<CloseCircleOutlined />}
        label={`${t('github.prWord')}: ${t(STATE_KEYS.closed.aria)}`}
        compact={compact}
      >
        {t('github.prStateClosedShort')}
      </GhTag>
    )
  }
  // `unknown`: GitHub never told the tracker the state (a manual link before its first fetch).
  const k = STATE_KEYS.unknown
  return (
    <GhTag icon={<PullRequestOutlined />} label={`${t('github.prWord')}: ${t(k.aria)}`} compact={compact}>
      {t(k.visible)}
    </GhTag>
  )
}

const REVIEW: Record<Exclude<ReviewState, 'none'>, { color?: string; icon: ReactNode; tagKey: TranslationKey }> = {
  review_required: { icon: <EyeOutlined />, tagKey: 'github.reviewTagNeeded' },
  approved: { color: 'success', icon: <CheckOutlined />, tagKey: 'github.reviewTagApproved' },
  changes_requested: {
    color: 'warning',
    icon: <ExclamationCircleOutlined />,
    tagKey: 'github.reviewTagChanges',
  },
}

// The lowercase review word, for the tag's screen-reader sentence.
const REVIEW_WORD: Record<Exclude<ReviewState, 'none'>, TranslationKey> = {
  review_required: 'github.reviewWordNeeded',
  approved: 'github.reviewWordApproved',
  changes_requested: 'github.reviewWordChanges',
}

/** `none` renders nothing, and so does a state this build doesn't know (a newer server). */
export const ReviewTag = ({ state, compact }: { state: ReviewState; compact?: boolean }) => {
  const { t } = useLanguageContext()
  if (state === 'none') return null
  const r = REVIEW[state] as (typeof REVIEW)[keyof typeof REVIEW] | undefined
  if (!r) return null
  const lower = t(REVIEW_WORD[state as Exclude<ReviewState, 'none'>])
  return (
    <GhTag color={r.color} icon={r.icon} label={t('github.reviewAria', { word: lower })} compact={compact}>
      {t(r.tagKey)}
    </GhTag>
  )
}

const CI: Record<Exclude<CiState, 'none'>, { color?: string; icon: ReactNode; tagKey: TranslationKey }> = {
  pending: { icon: <ClockCircleOutlined />, tagKey: 'github.ciTagRunning' },
  success: { color: 'success', icon: <CheckCircleOutlined />, tagKey: 'github.ciTagPassed' },
  failure: { color: 'error', icon: <CloseCircleOutlined />, tagKey: 'github.ciTagFailing' },
}

const CI_WORD: Record<Exclude<CiState, 'none'>, TranslationKey> = {
  pending: 'github.ciWordRunning',
  success: 'github.ciWordPassed',
  failure: 'github.ciWordFailing',
}

/** `none` renders nothing, and so does a state this build doesn't know (a newer server). */
export const CiTag = ({ state, compact }: { state: CiState; compact?: boolean }) => {
  const { t } = useLanguageContext()
  if (state === 'none') return null
  const c = CI[state] as (typeof CI)[keyof typeof CI] | undefined
  if (!c) return null
  const word = t(CI_WORD[state as Exclude<CiState, 'none'>])
  return (
    <GhTag color={c.color} icon={c.icon} label={t('github.ciAria', { word })} compact={compact}>
      {t(c.tagKey)}
    </GhTag>
  )
}

interface LinkedOnlyTagProps {
  ticketKey: string
  /** A linked-only branch is mentioned in its commits, a PR in its description or commits. */
  kind?: 'pr' | 'branch'
}

export const LinkedOnlyTag = ({ ticketKey, kind = 'pr' }: LinkedOnlyTagProps) => {
  const { t } = useLanguageContext()
  const title =
    kind === 'pr'
      ? t('github.linkedOnlyPrWhy', { key: ticketKey })
      : t('github.linkedOnlyBranchWhy', { key: ticketKey })
  return (
    <Explained title={title}>
      <GhTag icon={<LinkOutlined />} label={t('github.linkedOnlyAria', { why: title })}>
        {t('github.linkedOnly')}
      </GhTag>
    </Explained>
  )
}

export const RevertTag = () => {
  const { t } = useLanguageContext()
  const why = t('github.revertWhy')
  return (
    <Explained title={why}>
      <GhTag color="orange" icon={<RollbackOutlined />} label={t('github.revertAria', { why })}>
        {t('github.revert')}
      </GhTag>
    </Explained>
  )
}
