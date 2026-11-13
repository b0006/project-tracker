import type { SearchHit } from '@/entities/Ticket'

interface Exclude {
  /** The ticket the card is on: it can't need itself. */
  self: string
  /** Every key already in Needs or Blocks: a duplicate or a direct loop (UI-SPEC P10). */
  excluded: readonly string[]
}

/**
 * The tickets a picker offers from a search answer (UI-SPEC Contract 1 "Search"): ticket hits
 * only (a comment hit names its ticket too, so it would repeat it), one per ticket, in the
 * server's order (an exact key hit comes first), without the ticket itself and its two lists.
 */
export const pickerOptions = (hits: readonly SearchHit[] | undefined, { self, excluded }: Exclude): SearchHit[] => {
  const skip = new Set([self, ...excluded])
  const seen = new Set<number>()
  const out: SearchHit[] = []
  for (const h of hits ?? []) {
    if (h.kind !== 'ticket' || skip.has(h.ticket_key) || seen.has(h.ticket_id)) continue
    seen.add(h.ticket_id)
    out.push(h)
  }
  return out
}
