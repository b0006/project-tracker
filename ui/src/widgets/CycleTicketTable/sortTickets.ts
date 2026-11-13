import { PRIORITIES, STATUSES, type TicketReadiness } from '@/entities/Ticket'

// The fields the table reads. Both the generated `TicketResponse` (cycle detail) and the
// hand-written `Ticket` (ticket lists) satisfy it, so neither needs a cast.
export interface CycleTableTicket {
  id: number
  key: string
  title: string
  status: string
  priority: string
  assignees: number[]
  // Difficulty comes from the `size:*` label (shared/lib/tickets/difficulty).
  labels?: string[]
  // Badge fields (optional: every ticket response carries them, but the table works without).
  cycle_key?: string | null
  added_mid_cycle?: boolean
  carry_count?: number
  // Phase 9 (D-17): every server row carries it; optional so older cached rows still render.
  readiness?: TicketReadiness
}

const rank = (list: readonly string[], value: string) => {
  const i = list.indexOf(value)
  return i === -1 ? list.length : i
}

// Status in STATUSES order, then priority URGENT → LOW, then id (UI-SPEC "Cycle tickets table").
export const byStatusThenPriority = (a: CycleTableTicket, b: CycleTableTicket) =>
  rank(STATUSES, a.status) - rank(STATUSES, b.status) ||
  rank(PRIORITIES, b.priority) - rank(PRIORITIES, a.priority) ||
  a.id - b.id
