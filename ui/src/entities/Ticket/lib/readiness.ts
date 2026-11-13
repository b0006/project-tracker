import type { TicketReadiness } from '../model/types'

/** The statuses that can read `Ready`: a ticket that has not started yet. */
export const READY_STATUSES: readonly string[] = ['IDEA', 'BACKLOG', 'TODO']

/** Closed tickets wait on nothing and block nothing (D-02). */
const CLOSED_STATUSES: readonly string[] = ['DONE', 'WONTFIX']

export interface ReadinessView {
  /** Show `Ready`. */
  ready: boolean
  /** Show `Blocked by …` with these keys (empty: no tag). */
  blockedBy: string[]
  /** Show `Blocks {n}` after the first tag (0: no tag). */
  blocksCount: number
}

const NONE: ReadinessView = { ready: false, blockedBy: [], blocksCount: 0 }

/**
 * Which readiness tags a ticket shows, from its own status and its row readiness (Phase 9 D-02,
 * D-16; UI-SPEC P2 "Readiness tag"):
 * - DONE or WONTFIX: none (it no longer waits on or blocks anything);
 * - any open status with open needs: `Blocked by` with the keys;
 * - IDEA, BACKLOG or TODO with every need closed (or none): `Ready`;
 * - IN_PROGRESS, IN_REVIEW or BLOCKED with every need closed: no `Ready` (it already started);
 * - any open ticket with `blocks_count > 0`: plus `Blocks {n}`.
 * No readiness (an old cached row): none. The component only draws what this returns.
 */
export const readinessView = (status: string, readiness?: TicketReadiness | null): ReadinessView => {
  if (!readiness || CLOSED_STATUSES.includes(status)) return NONE
  const blockedBy = Array.isArray(readiness.blocked_by) ? readiness.blocked_by : []
  const blocksCount =
    typeof readiness.blocks_count === 'number' && readiness.blocks_count > 0 ? readiness.blocks_count : 0
  const ready = blockedBy.length === 0 && READY_STATUSES.includes(status)
  return { ready, blockedBy, blocksCount }
}

/** True when `readinessView` shows no tag at all (the table cell then shows a dash). */
export const isReadinessEmpty = (view: ReadinessView) =>
  !view.ready && view.blockedBy.length === 0 && view.blocksCount === 0
