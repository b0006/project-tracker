import { Space, Tooltip } from 'antd'
import {
  CloseCircleOutlined,
  EditOutlined,
  MergeOutlined,
  PullRequestOutlined,
} from '@ant-design/icons'
import type { ReactNode } from 'react'
import type { Language } from '@/shared/const/languages'
import { counted, translate, type CountForms, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import type { PrSummary } from '../model/types'
import { CiTag, GhTag, ReviewTag } from './GitHubTags'

interface Props {
  /** The ticket's `pr` summary from list and board rows (D-25); null or missing renders nothing. */
  pr?: PrSummary | null
}

const STATE: Record<
  PrSummary['state'],
  { color?: string; icon: ReactNode; textKey: TranslationKey; ariaKey: TranslationKey }
> = {
  draft: {
    icon: <EditOutlined />,
    textKey: 'github.prStateDraft',
    ariaKey: 'github.prWordDraft',
  },
  open: {
    color: 'green',
    icon: <PullRequestOutlined />,
    textKey: 'github.prStateOpen',
    ariaKey: 'github.prWordOpen',
  },
  merged: {
    color: 'purple',
    icon: <MergeOutlined />,
    textKey: 'github.prStateMerged',
    ariaKey: 'github.prWordMerged',
  },
  closed: {
    color: 'red',
    icon: <CloseCircleOutlined />,
    textKey: 'github.prStateClosed',
    ariaKey: 'github.prWordClosed',
  },
}

// The review words: the lowercase form goes in the screen-reader sentence and the tooltip, the
// capitalized one is the ReviewTag's visible text (GitHubTags).
const REVIEW: Record<
  Exclude<PrSummary['review'], 'none'>,
  { wordKey: TranslationKey; tagKey: TranslationKey }
> = {
  review_required: { wordKey: 'github.reviewWordNeeded', tagKey: 'github.reviewTagNeeded' },
  approved: { wordKey: 'github.reviewWordApproved', tagKey: 'github.reviewTagApproved' },
  changes_requested: { wordKey: 'github.reviewWordChanges', tagKey: 'github.reviewTagChanges' },
}

const CI: Record<Exclude<PrSummary['ci'], 'none'>, { wordKey: TranslationKey }> = {
  pending: { wordKey: 'github.ciWordRunning' },
  success: { wordKey: 'github.ciWordPassed' },
  failure: { wordKey: 'github.ciWordFailing' },
}

const PR_FORMS: CountForms = {
  one: 'pull request',
  many: 'pull requests',
  ruOne: 'пул-реквест',
  ruFew: 'пул-реквеста',
  ruMany: 'пул-реквестов',
}

/** The tooltip's words for the summary's review/CI states; `none` renders nothing in the map. */
const reviewWord = (review: PrSummary['review'], language: Language): string | null =>
  review === 'none' ? null : translate(language, REVIEW[review].wordKey)
const ciWord = (ci: PrSummary['ci'], language: Language): string | null =>
  ci === 'none' ? null : translate(language, CI[ci].wordKey)

/**
 * The PR badge on board cards and ticket list rows (GH-05, D-25, UI-SPEC U8 / Interaction
 * Contract 2). One outlined state tag for the most advanced driving PR, plus compact
 * `Changes requested` / `CI failing` tags only while the PR is still open and they apply; count,
 * review and CI details go in the tooltip and the tag's screen-reader text (`Pull request: open,
 * review needed, CI failing`). The compact tags are `aria-hidden`: the state tag's text already
 * says them, so the badge is read once. Reads only the four summary fields, renders them as React text, and
 * the tags are plain spans: not focusable, no pointer handlers, so a card drag that starts on the
 * badge still moves the card. The state and verdict values (`open`, `merged`, …) are the stored
 * codes: the tooltip names them verbatim in every language.
 */
export const PrBadge = ({ pr }: Props) => {
  const { t, language } = useLanguageContext()
  if (!pr) return null
  const s = STATE[pr.state]
  if (!s) return null
  const review = reviewWord(pr.review, language)
  const ci = ciWord(pr.ci, language)
  const isOpen = pr.state === 'open' || pr.state === 'draft'
  const changesRequested = isOpen && pr.review === 'changes_requested'
  const ciFailing = isOpen && pr.ci === 'failure'

  // `Pull request: open, review needed, CI failing`: the review word belongs to an open PR only
  // (a draft has none; a merged or closed PR's review no longer needs anyone).
  const parts = [`${t('github.prWord')}: ${t(s.ariaKey)}`]
  if (pr.state === 'open' && review) parts.push(review)
  else if (changesRequested) parts.push(t('github.reviewWordChanges'))
  if (ciFailing) parts.push(t('github.ciTagFailing'))
  const label = parts.join(', ')

  const tooltip =
    `${counted(pr.count, language, PR_FORMS)}. ` +
    t('github.prTooltipMost', {
      state: pr.state,
      review: review ?? t('github.noneWord'),
      ci: ci ?? t('github.noneWord'),
    })

  return (
    <Tooltip title={tooltip}>
      <span>
        <Space size={4} wrap>
          <GhTag color={s.color} icon={s.icon} label={label} compact>
            {t(s.textKey)}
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
