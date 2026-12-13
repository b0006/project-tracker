import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

/**
 * The `forbidden` line on every assignee surface (New ticket, the ticket sidebar, the bulk bar;
 * UI-SPEC P11). The server refuses a change to someone else's assignment from anyone who is not a
 * lead or a sub-lead (D-01). The global `forbidden` copy stays "Only a lead can do that." for every
 * other lead-only action, so the assignee surfaces override it with this one line.
 */
export const assigneesForbidden = (language: Language = 'en'): string =>
  translate(language, 'ticket.assigneesForbidden')

/**
 * The `forbidden` line on a plain member's own **Assign me** / **Unassign me** (the sidebar). That
 * request only ever changes the member, so a refusal means the ticket's assignees changed after
 * the list was read, never the role (WR-02): the ticket is reloaded and the member tries again.
 */
export const selfAssignStale = (language: Language = 'en'): string =>
  translate(language, 'ticket.selfAssignStale')

/** The bulk bar's line for the same case: one or more of the selected tickets changed (WR-02). */
export const selfAssignStaleBulk = (language: Language = 'en'): string =>
  translate(language, 'ticket.selfAssignStaleBulk')

/** `list` with `id` added at the end (order kept, no duplicate). */
export const withAssignee = (list: readonly number[], id: number): number[] =>
  list.includes(id) ? [...list] : [...list, id]

/** `list` without `id` (order kept). */
export const withoutAssignee = (list: readonly number[], id: number): number[] =>
  list.filter((x) => x !== id)
