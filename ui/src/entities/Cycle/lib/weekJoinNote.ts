import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

interface Moved {
  /** The cycle key the server answered with after the move. */
  cycle_key?: string | null
  /** The server's flag: the ticket joined a running week as unplanned work. */
  added_mid_cycle?: boolean
}

/**
 * The "Added to this week…" sentence after a status change, or undefined (D-22). A move into
 * IN_PROGRESS adds the ticket to the active week. Say so only when the server's `cycle_key`
 * actually changed to this week, and claim mid-cycle work only when the server says
 * `added_mid_cycle` (an early-activated next week joins as planned work). `thisWeek` is the
 * current cycle's key, when known. The board and the ticket page share this rule, so the same move
 * reads the same on both (UI-SPEC "WIP warning toast", line 1).
 */
export const weekJoinNote = (
  status: string,
  before: string | null | undefined,
  res: Moved,
  thisWeek: string | undefined,
  language: Language = 'en',
): string | undefined => {
  const joined =
    status === 'IN_PROGRESS' &&
    !!res.cycle_key &&
    res.cycle_key !== (before ?? null) &&
    (!thisWeek || res.cycle_key === thisWeek)
  if (!joined) return undefined
  return translate(language, res.added_mid_cycle ? 'cycle.addedMidCycle' : 'cycle.addedThisWeek')
}
