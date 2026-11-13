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
 */

/** Fallback words for kinds without their own sentence. */
export const KIND_LABEL: Record<string, string> = {
  CREATE: 'created',
  EDIT: 'edited',
  STATUS_CHANGE: 'status change',
  ASSIGNEE_CHANGE: 'reassigned',
  COMMENT_ADD: 'commented',
  ATTACHMENT_ADD: 'attached',
  CLOSE: 'closed',
  REOPEN: 'reopened',
  CYCLE_CHANGE: 'cycle change',
  GIT_LINK: 'GitHub update',
  PHASE_CHANGE: 'phase change',
  TZ_CHANGE: 'ТЗ links',
  DEPENDENCY_CHANGE: 'dependencies',
}

export const SYSTEM_ACTOR = 'Tracker'
export const GITHUB_ACTOR = 'GitHub'

const keyOrNone = (v: unknown) => (typeof v === 'string' && v ? v : 'none')

const describeCycleChange = (p: Record<string, unknown>): string => {
  const from = typeof p.from === 'string' && p.from ? p.from : null
  const to = typeof p.to === 'string' && p.to ? p.to : null
  if (p.reason === 'plan' && !from && to) return `added it to ${to}`
  if (p.reason === 'plan' && from && !to) return `removed it from ${from}`
  if (p.reason === 'auto_add' && to) return `added it to ${to} on moving to IN_PROGRESS`
  if (p.reason === 'carry_over' && from && to) return `carried it over from ${from} to ${to}`
  return `cycle ${keyOrNone(p.from)} → ${keyOrNone(p.to)}`
}

const prNumber = (v: unknown): number | null =>
  typeof v === 'number' && Number.isInteger(v) && v > 0 ? v : null

const nonEmpty = (v: unknown): string | null => (typeof v === 'string' && v ? v : null)

/** A roadmap move (D-05, U28): the numbers are the ones the phases had when it happened. */
const describePhaseChange = (p: Record<string, unknown>): string => {
  const from = nonEmpty(p.from)
  const to = nonEmpty(p.to)
  if (!from && to) return `moved it to phase ${to}`
  if (from && to) return `moved it from phase ${from} to phase ${to}`
  if (from && !to) return `removed it from phase ${from}`
  return `phase ${keyOrNone(p.from)} → ${keyOrNone(p.to)}`
}

// More codes or keys than this on one side read "and {m} more" (UI-SPEC U21, Phase 9 P14).
const LIST_SHOWN = 3

const stringList = (v: unknown): string[] | null =>
  Array.isArray(v) && v.every((c) => typeof c === 'string' && c) ? (v as string[]) : null

/** `TZ-CHAT-03, TZ-CHAT-04` or `TZ-BE-01, TZ-BE-02, TZ-BE-03 and 4 more`. */
const shortList = (codes: string[]): string => {
  const shown = codes.slice(0, LIST_SHOWN).join(', ')
  const rest = codes.length - LIST_SHOWN
  return rest > 0 ? `${shown} and ${rest} more` : shown
}

/**
 * A change of the ticket's ТЗ links (D-10, U21): `linked …`, `unlinked …` or both. Import-made
 * links read the same. Both sides join with ` and `, or with `; ` when a side is cut short, so
 * the sentence never has two "and"s (`linked A, B, C and 4 more; unlinked D`). An empty or
 * malformed payload reads the kind word.
 */
const describeTzChange = (p: Record<string, unknown>): string => {
  const added = stringList(p.added ?? [])
  const removed = stringList(p.removed ?? [])
  if (!added || !removed || added.length + removed.length === 0) return KIND_LABEL.TZ_CHANGE
  const parts = [
    ...(added.length ? [`linked ${shortList(added)}`] : []),
    ...(removed.length ? [`unlinked ${shortList(removed)}`] : []),
  ]
  const cut = added.length > LIST_SHOWN || removed.length > LIST_SHOWN
  return parts.join(cut ? '; ' : ' and ')
}

/**
 * A change of the ticket's Needs (Phase 9 D-06, UI-SPEC P14): `added UL-7 to Needs`,
 * `removed UL-9 from Needs`, or both (`added UL-7 to Needs and removed UL-9`). The same 3-shown,
 * `and {m} more` and `; ` rules as the ТЗ line; backfill-made links read the same. The keys are
 * server-made strings rendered as text. An empty or malformed payload reads the kind word.
 */
const describeDependencyChange = (p: Record<string, unknown>): string => {
  const added = stringList(p.added ?? [])
  const removed = stringList(p.removed ?? [])
  if (!added || !removed || added.length + removed.length === 0) return KIND_LABEL.DEPENDENCY_CHANGE
  const addedText = added.length ? `added ${shortList(added)} to Needs` : null
  if (!addedText) return `removed ${shortList(removed)} from Needs`
  if (!removed.length) return addedText
  const cut = added.length > LIST_SHOWN || removed.length > LIST_SHOWN
  return `${addedText}${cut ? '; ' : ' and '}removed ${shortList(removed)}`
}

/** `· from PR #12` / `· from branch feat/UL-42-login` on a GitHub-driven move. */
const statusSuffix = (p: Record<string, unknown>): string => {
  if (p.source !== 'github') return ''
  const pr = prNumber(p.pr)
  if (pr) return ` · from PR #${pr}`
  const ref = nonEmpty(p.ref)
  return ref ? ` · from branch ${ref}` : ''
}

const REVIEW_WORD: Record<string, string> = {
  approved: 'approved',
  changes_requested: 'changes requested',
  review_required: 'review needed',
}

const CI_WORD: Record<string, string> = {
  failure: 'CI failing',
  success: 'CI passed',
  pending: 'CI running',
}

/** One short summary per GIT_LINK `change` (D-17); anything unexpected reads "GitHub update". */
const describeGitLink = (p: Record<string, unknown>): string => {
  const pr = prNumber(p.pr)
  const ref = nonEmpty(p.ref)
  const subject = p.kind === 'branch' ? (ref ? `branch ${ref}` : null) : pr ? `PR #${pr}` : null
  const fallback = KIND_LABEL.GIT_LINK
  switch (p.change) {
    case 'linked':
      return subject ? `linked ${subject}` : fallback
    case 'revert_linked':
      return subject ? `linked revert ${subject} (it doesn't move the ticket)` : fallback
    case 'unlinked':
      return subject ? `unlinked ${subject}` : fallback
    case 'linked_manually':
      return pr ? `linked PR #${pr} by hand` : fallback
    case 'review_requested':
      // Phase 6 D-07: GitHub asked the notified teammate to review this PR.
      return pr ? `PR #${pr}: review requested` : fallback
    case 'review_changed': {
      const word = REVIEW_WORD[String(p.review)]
      return pr && word ? `PR #${pr}: ${word}` : fallback
    }
    case 'ci_changed': {
      const word = CI_WORD[String(p.ci)]
      return pr && word ? `PR #${pr}: ${word}` : fallback
    }
    default:
      return fallback
  }
}

const describeSummary = (e: ActivityEvent): string => {
  const p = (e.payload_json ?? {}) as Record<string, unknown>
  switch (e.kind) {
    case 'CREATE': return p.title ? `created: ${String(p.title)}` : 'created the ticket'
    case 'EDIT': return `edited ${String(p.field ?? 'ticket')}`
    case 'STATUS_CHANGE': return `status ${p.from} → ${p.to}${statusSuffix(p)}`
    case 'ASSIGNEE_CHANGE': return 'assignee changed'
    case 'AREA_CHANGE': return `area ${p.from} → ${p.to}`
    case 'PRIORITY_CHANGE': return `priority ${p.from} → ${p.to}`
    case 'TYPE_CHANGE': return `type ${p.from} → ${p.to}`
    case 'LABEL_CHANGE': return 'labels updated'
    case 'COMMENT_ADD': return `commented: "${String(p.excerpt ?? '')}"`
    case 'COMMENT_EDIT': return 'edited a comment'
    case 'COMMENT_DELETE': return 'deleted a comment'
    case 'ATTACHMENT_ADD': return `attached ${String(p.filename ?? '')}`
    case 'ATTACHMENT_DELETE': return `removed ${String(p.filename ?? 'attachment')}`
    case 'CLOSE': return 'closed'
    case 'REOPEN': return 'reopened'
    case 'CYCLE_CHANGE': return describeCycleChange(p)
    case 'GIT_LINK': return describeGitLink(p)
    case 'PHASE_CHANGE': return describePhaseChange(p)
    case 'TZ_CHANGE': return describeTzChange(p)
    case 'DEPENDENCY_CHANGE': return describeDependencyChange(p)
    default: return KIND_LABEL[e.kind] ?? String(e.kind).toLowerCase().replace(/_/g, ' ')
  }
}

const describeActor = (
  event: ActivityEvent,
  nameOf: (id: number | null | undefined) => string,
): string => {
  if (event.actor_id == null) return SYSTEM_ACTOR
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
): { actor: string; summary: string } => ({
  actor: describeActor(event, nameOf),
  summary: describeSummary(event),
})
