/**
 * The `forbidden` line on every assignee surface (New ticket, the ticket sidebar, the bulk bar;
 * UI-SPEC P11). The server refuses a change to someone else's assignment from anyone who is not a
 * lead or a sub-lead (D-01). The global `forbidden` copy stays "Only a lead can do that." for every
 * other lead-only action, so the assignee surfaces override it with this one line.
 */
export const ASSIGNEES_FORBIDDEN =
  'Only a lead or a sub-lead can assign other people. You can still assign or unassign yourself.'

/**
 * The `forbidden` line on a plain member's own **Assign me** / **Unassign me** (the sidebar). That
 * request only ever changes the member, so a refusal means the ticket's assignees changed after
 * the list was read, never the role (WR-02): the ticket is reloaded and the member tries again.
 */
export const SELF_ASSIGN_STALE =
  'This ticket changed while you were looking. It has been reloaded; try again.'

/** The bulk bar's line for the same case: one or more of the selected tickets changed (WR-02). */
export const SELF_ASSIGN_STALE_BULK =
  'Some tickets changed while you were looking. They have been reloaded; try again.'

/** `list` with `id` added at the end (order kept, no duplicate). */
export const withAssignee = (list: readonly number[], id: number): number[] =>
  list.includes(id) ? [...list] : [...list, id]

/** `list` without `id` (order kept). */
export const withoutAssignee = (list: readonly number[], id: number): number[] =>
  list.filter((x) => x !== id)
