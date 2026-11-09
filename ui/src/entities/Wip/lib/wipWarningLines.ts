import type { WipWarning } from '@/shared/api'

/**
 * The toast lines for the `wip_warnings` a take or a ticket PATCH answers (D-06, UI-SPEC "WIP
 * warning toast", U7). The wording mirrors `wip_service.warning_message` on the server (the MCP
 * line), plus a third-person line for another assignee. The server's order is kept: the actor
 * first, then the roster, then the review queue. Names prefer the client's users list, then the
 * server's `name`, then "a teammate". Plain strings, so a name renders as text (T-05.4-20).
 */
export const wipWarningLines = (
  warnings: readonly WipWarning[],
  meId: number | undefined,
  nameOf: (id: number) => string | undefined,
): string[] =>
  warnings.map((w) => {
    if (w.kind === 'review') {
      return `WIP warning: review queue is over its limit (${w.count}/${w.limit}). Review first.`
    }
    if (w.user_id != null && w.user_id === meId) {
      return (
        `WIP warning: you now have ${w.count} tickets in progress (limit ${w.limit}). ` +
        'Finish or move one before starting another.'
      )
    }
    const name = (w.user_id != null ? nameOf(w.user_id) : undefined) ?? w.name ?? 'a teammate'
    return `WIP warning: ${name} now has ${w.count} tickets in progress (limit ${w.limit}).`
  })
