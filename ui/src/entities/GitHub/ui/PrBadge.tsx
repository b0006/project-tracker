import { Space, Tooltip } from 'antd'
import {
  CloseCircleOutlined,
  EditOutlined,
  MergeOutlined,
  PullRequestOutlined,
} from '@ant-design/icons'
import type { ReactNode } from 'react'
import { plural } from '@/shared/lib/plural'
import type { PrSummary } from '../model/types'
import { CiTag, GhTag, ReviewTag } from './GitHubTags'

interface Props {
  /** The ticket's `pr` summary from list and board rows (D-25); null or missing renders nothing. */
  pr?: PrSummary | null
}

const STATE: Record<
  PrSummary['state'],
  { color?: string; icon: ReactNode; text: string; aria: string }
> = {
  draft: { icon: <EditOutlined />, text: 'Draft PR', aria: 'draft' },
  open: { color: 'green', icon: <PullRequestOutlined />, text: 'PR open', aria: 'open' },
  merged: { color: 'purple', icon: <MergeOutlined />, text: 'Merged', aria: 'merged' },
  closed: {
    color: 'red',
    icon: <CloseCircleOutlined />,
    text: 'PR closed',
    aria: 'closed without merging',
  },
}

const REVIEW_WORD: Record<PrSummary['review'], string | null> = {
  none: null,
  review_required: 'review needed',
  approved: 'approved',
  changes_requested: 'changes requested',
}

const CI_WORD: Record<PrSummary['ci'], string | null> = {
  none: null,
  pending: 'running',
  success: 'passed',
  failure: 'failing',
}

/**
 * The PR badge on board cards and ticket list rows (GH-05, D-25, UI-SPEC U8 / Interaction
 * Contract 2). One outlined state tag for the most advanced driving PR, plus compact
 * `Changes requested` / `CI failing` tags only while the PR is still open and they apply; count,
 * review and CI details go in the tooltip and the tag's screen-reader text (`Pull request: open,
 * review needed, CI failing`). The compact tags are `aria-hidden`: the state tag's text already
 * says them, so the badge is read once. Reads only the four summary fields, renders them as React text, and
 * the tags are plain spans: not focusable, no pointer handlers, so a card drag that starts on the
 * badge still moves the card.
 */
export const PrBadge = ({ pr }: Props) => {
  if (!pr) return null
  const s = STATE[pr.state]
  if (!s) return null
  const review = REVIEW_WORD[pr.review] ?? null
  const ci = CI_WORD[pr.ci] ?? null
  const isOpen = pr.state === 'open' || pr.state === 'draft'
  const changesRequested = isOpen && pr.review === 'changes_requested'
  const ciFailing = isOpen && pr.ci === 'failure'

  // `Pull request: open, review needed, CI failing`: the review word belongs to an open PR only
  // (a draft has none; a merged or closed PR's review no longer needs anyone).
  const parts = [`Pull request: ${s.aria}`]
  if (pr.state === 'open' && review) parts.push(review)
  else if (changesRequested) parts.push('changes requested')
  if (ciFailing) parts.push('CI failing')
  const label = parts.join(', ')

  const tooltip =
    `${plural(pr.count, 'pull request')}. Most advanced: ${pr.state}. ` +
    `Review: ${review ?? 'none'}. CI: ${ci ?? 'none'}.`

  return (
    <Tooltip title={tooltip}>
      <span>
        <Space size={4} wrap>
          <GhTag color={s.color} icon={s.icon} label={label} compact>
            {s.text}
          </GhTag>
          {/* The state tag's hidden text already says both (R2 ui WR-01), so the compact tags are
              visual only; each keeps its own Space item so the gap between them stays. */}
          {changesRequested && (
            <span aria-hidden="true">
              <ReviewTag state="changes_requested" compact />
            </span>
          )}
          {ciFailing && (
            <span aria-hidden="true">
              <CiTag state="failure" compact />
            </span>
          )}
        </Space>
      </span>
    </Tooltip>
  )
}
