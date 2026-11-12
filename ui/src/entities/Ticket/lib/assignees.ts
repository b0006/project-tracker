/**
 * The `forbidden` line on every assignee surface (New ticket, the ticket sidebar, the bulk bar;
 * UI-SPEC P11). The server refuses a change to someone else's assignment from anyone who is not a
 * lead or a sub-lead (D-01). The global `forbidden` copy stays "Only a lead can do that." for every
 * other lead-only action, so the assignee surfaces override it with this one line.
 */
export const ASSIGNEES_FORBIDDEN =
  'Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself.'

/** `list` with `id` added at the end (order kept, no duplicate). */
export const withAssignee = (list: readonly number[], id: number): number[] =>
  list.includes(id) ? [...list] : [...list, id]

/** `list` without `id` (order kept). */
export const withoutAssignee = (list: readonly number[], id: number): number[] =>
  list.filter((x) => x !== id)
