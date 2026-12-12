import type { Language } from '@/shared/const/languages'
import { translate, type TranslationKey } from '@/shared/lib/i18n'
import type { ActivityEvent } from '../model/types'

/**
 * The one summary of an activity event, shared by the ticket timeline, the notifications drawer
 * and the dashboard's "Updates on tickets I watch" (D-13, UI-SPEC U19). It replaces three local
 * copies that had drifted apart; each existing kind keeps the wording it had in at least one of
 * them. Summaries are plain strings, rendered as React text, never as HTML.
 *
 * The system actor (`actor_id: null`: lazy close, carry-over, CLI) is credited to "Tracker".
 * GitHub-driven events (D-17, UI-SPEC U28) credit the mapped teammate; the `github` system user
 * is not in the users list (D-18), so a miss on an event with `source: "github"` reads "GitHub".
 *
 * Every prose string goes through `translate(language, key, params)`; the caller passes the
 * active language (React callers read it from `useLanguageContext`). `KIND_LABEL` and
 * `SYSTEM_ACTOR` stay as the English fallback words (the `en` source of truth), so a caller that
 * has not been migrated to a language-aware read keeps compiling and reads English. `GITHUB_ACTOR`
 * and any brand/tech value (`GitHub`, `PR #`, branch names, `UL-` keys, «ТЗ») stay verbatim.
 */

/** The translation key of each kind's fallback word. */
const KIND_KEY: Record<string, TranslationKey> = {
  CREATE: 'notifications.kind.created',
  EDIT: 'notifications.kind.edited',
  STATUS_CHANGE: 'notifications.kind.statusChange',
  ASSIGNEE_CHANGE: 'notifications.kind.reassigned',
  COMMENT_ADD: 'notifications.kind.commented',
  ATTACHMENT_ADD: 'notifications.kind.attached',
  CLOSE: 'notifications.kind.closed',
  REOPEN: 'notifications.kind.reopened',
  CYCLE_CHANGE: 'notifications.kind.cycleChange',
  GIT_LINK: 'notifications.kind.githubUpdate',
  PHASE_CHANGE: 'notifications.kind.phaseChange',
  TZ_CHANGE: 'notifications.kind.tzLinks',
  DEPENDENCY_CHANGE: 'notifications.kind.dependencies',
}

/** The English fallback words for kinds without their own sentence (source of truth: `en`). */
export const KIND_LABEL: Record<string, string> = Object.fromEntries(
  Object.entries(KIND_KEY).map(([kind, key]) => [kind, translate('en', key)]),
) as Record<string, string>

export const SYSTEM_ACTOR = translate('en', 'notifications.actorTracker')
export const GITHUB_ACTOR = 'GitHub'

const keyOrNone = (v: unknown) => (typeof v === 'string' && v ? v : 'none')

const describeCycleChange = (p: Record<string, unknown>, language: Language): string => {
  const from = typeof p.from === 'string' && p.from ? p.from : null
  const to = typeof p.to === 'string' && p.to ? p.to : null
  if (p.reason === 'plan' && !from && to) return translate(language, 'notifications.cycleAdded', { to })
  if (p.reason === 'plan' && from && !to) return translate(language, 'notifications.cycleRemoved', { from })
  if (p.reason === 'auto_add' && to) return translate(language, 'notifications.cycleAddedInProgress', { to })
  if (p.reason === 'carry_over' && from && to)
    return translate(language, 'notifications.cycleCarriedOver', { from, to })
  return translate(language, 'notifications.cycleArrow', {
    from: keyOrNone(p.from),
    to: keyOrNone(p.to),
  })
}

const prNumber = (v: unknown): number | null =>
  typeof v === 'number' && Number.isInteger(v) && v > 0 ? v : null

const nonEmpty = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)

/** A roadmap move (D-05, U28): the numbers are the ones the phases had when it happened. */
const describePhaseChange = (p: Record<string, unknown>, language: Language): string => {
  const from = nonEmpty(p.from)
  const to = nonEmpty(p.to)
  if (!from && to) return translate(language, 'notifications.phaseMovedTo', { to })
  if (from && to) return translate(language, 'notifications.phaseMovedBetween', { from, to })
  if (from && !to) return translate(language, 'notifications.phaseRemovedFrom', { from })
  return translate(language, 'notifications.phaseArrow', {
    from: keyOrNone(p.from),
    to: keyOrNone(p.to),
  })
}

// More codes or keys than this on one side read "and {m} more" (UI-SPEC U21, Phase 9 P14).
const LIST_SHOWN = 3

const stringList = (v: unknown): string[] | null =>
  Array.isArray(v) && v.every((c) => typeof c === 'string' && c) ? (v as string[]) : null

/** `TZ-CHAT-03, TZ-CHAT-04` or `TZ-BE-01, TZ-BE-02, TZ-BE-03 and 4 more`. */
const shortList = (codes: string[], language: Language): string => {
  const shown = codes.slice(0, LIST_SHOWN).join(', ')
  const rest = codes.length - LIST_SHOWN
  return rest > 0 ? translate(language, 'notifications.andMore', { list: shown, count: rest }) : shown
}

/**
 * A change of the ticket's ТЗ links (D-10, U21): `linked …`, `unlinked …` or both. Import-made
 * links read the same. Both sides join with ` and `, or with `; ` when a side is cut short, so
 * the sentence never has two "and"s (`linked A, B, C and 4 more; unlinked D`). An empty or
 * malformed payload reads the kind word.
 */
const describeTzChange = (p: Record<string, unknown>, language: Language): string => {
  const added = stringList(p.added ?? [])
  const removed = stringList(p.removed ?? [])
  if (!added || !removed || added.length + removed.length === 0)
    return translate(language, KIND_KEY.TZ_CHANGE)
  const parts = [
    ...(added.length ? [translate(language, 'notifications.linked', { list: shortList(added, language) })] : []),
    ...(removed.length
      ? [translate(language, 'notifications.unlinked', { list: shortList(removed, language) })]
      : []),
  ]
  const cut = added.length > LIST_SHOWN || removed.length > LIST_SHOWN
  return parts.join(cut ? '; ' : translate(language, 'notifications.and'))
}

/**
 * A change of the ticket's Needs (Phase 9 D-06, UI-SPEC P14): `added UL-7 to Needs`,
 * `removed UL-9 from Needs`, or both (`added UL-7 to Needs and removed UL-9`). The same 3-shown,
 * `and {m} more` and `; ` rules as the ТЗ line; backfill-made links read the same. The keys are
 * server-made strings rendered as text. An empty or malformed payload reads the kind word.
 */
const describeDependencyChange = (p: Record<string, unknown>, language: Language): string => {
  const added = stringList(p.added ?? [])
  const removed = stringList(p.removed ?? [])
  if (!added || !removed || added.length + removed.length === 0)
    return translate(language, KIND_KEY.DEPENDENCY_CHANGE)
  const addedText = added.length
    ? translate(language, 'notifications.addedToNeeds', { list: shortList(added, language) })
    : null
  if (!addedText)
    return translate(language, 'notifications.removedFromNeeds', { list: shortList(removed, language) })
  if (!removed.length) return addedText
  const cut = added.length > LIST_SHOWN || removed.length > LIST_SHOWN
  return `${addedText}${cut ? '; ' : translate(language, 'notifications.and')}${translate(
    language,
    'notifications.removed',
    { list: shortList(removed, language) },
  )}`
}

/** `· from PR #12` / `· from branch feat/UL-42-login` on a GitHub-driven move. */
const statusSuffix = (p: Record<string, unknown>, language: Language): string => {
  if (p.source !== 'github') return ''
  const pr = prNumber(p.pr)
  if (pr) return translate(language, 'notifications.fromPr', { pr })
  const ref = nonEmpty(p.ref)
  return ref ? translate(language, 'notifications.fromBranch', { ref }) : ''
}

const REVIEW_KEY: Record<string, TranslationKey> = {
  approved: 'notifications.review.approved',
  changes_requested: 'notifications.review.changesRequested',
  review_required: 'notifications.review.reviewNeeded',
}

const CI_KEY: Record<string, TranslationKey> = {
  failure: 'notifications.ci.failing',
  success: 'notifications.ci.passed',
  pending: 'notifications.ci.running',
}

/** One short summary per GIT_LINK `change` (D-17); anything unexpected reads "GitHub update". */
const describeGitLink = (p: Record<string, unknown>, language: Language): string => {
  const pr = prNumber(p.pr)
  const ref = nonEmpty(p.ref)
  const subject =
    p.kind === 'branch'
      ? ref
        ? translate(language, 'notifications.branch', { ref })
        : null
      : pr
        ? translate(language, 'notifications.prRef', { pr })
        : null
  const fallback = translate(language, KIND_KEY.GIT_LINK)
  switch (p.change) {
    case 'linked':
      return subject ? translate(language, 'notifications.linked', { list: subject }) : fallback
    case 'revert_linked':
      return subject ? translate(language, 'notifications.linkedRevert', { subject }) : fallback
    case 'unlinked':
      return subject ? translate(language, 'notifications.unlinked', { list: subject }) : fallback
    case 'linked_manually':
      return pr ? translate(language, 'notifications.linkedByHand', { pr }) : fallback
    case 'review_requested':
      // Phase 6 D-07: GitHub asked the notified teammate to review this PR.
      return pr ? translate(language, 'notifications.prReviewRequested', { pr }) : fallback
    case 'review_changed': {
      const key = REVIEW_KEY[String(p.review)]
      return pr && key
        ? translate(language, 'notifications.prReviewWord', { pr, word: translate(language, key) })
        : fallback
    }
    case 'ci_changed': {
      const key = CI_KEY[String(p.ci)]
      return pr && key
        ? translate(language, 'notifications.prCiWord', { pr, word: translate(language, key) })
        : fallback
    }
    default:
      return fallback
  }
}

const describeSummary = (e: ActivityEvent, language: Language): string => {
  const p = (e.payload_json ?? {}) as Record<string, unknown>
  switch (e.kind) {
    case 'CREATE':
      return p.title
        ? translate(language, 'notifications.createdTitle', { title: String(p.title) })
        : translate(language, 'notifications.createdTicket')
    case 'EDIT':
      return translate(language, 'notifications.editedField', { field: String(p.field ?? 'ticket') })
    case 'STATUS_CHANGE':
      return translate(language, 'notifications.statusArrow', {
        from: String(p.from),
        to: String(p.to),
      }) + statusSuffix(p, language)
    case 'ASSIGNEE_CHANGE':
      return translate(language, 'notifications.assigneeChanged')
    case 'AREA_CHANGE':
      return translate(language, 'notifications.areaArrow', { from: String(p.from), to: String(p.to) })
    case 'PRIORITY_CHANGE':
      return translate(language, 'notifications.priorityArrow', {
        from: String(p.from),
        to: String(p.to),
      })
    case 'TYPE_CHANGE':
      return translate(language, 'notifications.typeArrow', { from: String(p.from), to: String(p.to) })
    case 'LABEL_CHANGE':
      return translate(language, 'notifications.labelsUpdated')
    case 'COMMENT_ADD':
      return translate(language, 'notifications.commentedExcerpt', { excerpt: String(p.excerpt ?? '') })
    case 'COMMENT_EDIT':
      return translate(language, 'notifications.editedComment')
    case 'COMMENT_DELETE':
      return translate(language, 'notifications.deletedComment')
    case 'ATTACHMENT_ADD':
      return translate(language, 'notifications.attachedFile', { file: String(p.filename ?? '') })
    case 'ATTACHMENT_DELETE':
      return translate(language, 'notifications.removedFile', {
        file: String(p.filename ?? translate(language, 'notifications.attachment')),
      })
    case 'CLOSE':
      return translate(language, KIND_KEY.CLOSE)
    case 'REOPEN':
      return translate(language, KIND_KEY.REOPEN)
    case 'CYCLE_CHANGE':
      return describeCycleChange(p, language)
    case 'GIT_LINK':
      return describeGitLink(p, language)
    case 'PHASE_CHANGE':
      return describePhaseChange(p, language)
    case 'TZ_CHANGE':
      return describeTzChange(p, language)
    case 'DEPENDENCY_CHANGE':
      return describeDependencyChange(p, language)
    default:
      return KIND_LABEL[e.kind] ?? String(e.kind).toLowerCase().replace(/_/g, ' ')
  }
}

const describeActor = (
  event: ActivityEvent,
  nameOf: (id: number | null | undefined) => string,
  language: Language,
): string => {
  if (event.actor_id == null) return translate(language, 'notifications.actorTracker')
  const name = nameOf(event.actor_id)
  // `useUsersById` falls back to `#id` for an id outside the users list: on a GitHub-driven event
  // that is the `github` system user (D-18).
  const p = (event.payload_json ?? {}) as Record<string, unknown>
  if (p.source === 'github' && name === `#${event.actor_id}`) return GITHUB_ACTOR
  return name
}

export const describeEvent = (
  event: ActivityEvent,
  nameOf: (id: number | null | undefined) => string,
  language: Language = 'en',
): { actor: string; summary: string } => ({
  actor: describeActor(event, nameOf, language),
  summary: describeSummary(event, language),
})
