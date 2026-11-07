import type { ActivityEvent } from '../model/types'

/**
 * The one summary of an activity event, shared by the ticket timeline, the notifications drawer
 * and the dashboard's "Updates on tickets I watch" (D-13, UI-SPEC U19). It replaces three local
 * copies that had drifted apart; each existing kind keeps the wording it had in at least one of
 * them. Summaries are plain strings, rendered as React text, never as HTML.
 *
 * The system actor (`actor_id: null`: lazy close, carry-over, CLI) is credited to "Tracker".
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
}

export const SYSTEM_ACTOR = 'Tracker'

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

const describeSummary = (e: ActivityEvent): string => {
  const p = (e.payload_json ?? {}) as Record<string, unknown>
  switch (e.kind) {
    case 'CREATE': return p.title ? `created: ${String(p.title)}` : 'created the ticket'
    case 'EDIT': return `edited ${String(p.field ?? 'ticket')}`
    case 'STATUS_CHANGE': return `status ${p.from} → ${p.to}`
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
    default: return KIND_LABEL[e.kind] ?? String(e.kind).toLowerCase().replace(/_/g, ' ')
  }
}

export const describeEvent = (
  event: ActivityEvent,
  nameOf: (id: number | null | undefined) => string,
): { actor: string; summary: string } => ({
  actor: event.actor_id == null ? SYSTEM_ACTOR : nameOf(event.actor_id),
  summary: describeSummary(event),
})
