// The timeline's two summary sentences (ADR 0031): words for the server's overall `track`.
import type { RoadmapTrack } from '@/entities/Phase'
import { plural } from '@/shared/lib/plural'

/** The overall sentence: what the plan expects by today against what is done, in tickets. */
export const overallLine = (track: RoadmapTrack): string => {
  const { done, expected_done: expected, total } = track
  if (total === 0) return 'The dated phases have no tickets yet.'
  return `By today the plan expects ${expected} of ${plural(total, 'ticket')} done; ${done} ${done === 1 ? 'is' : 'are'} done.`
}

/** `2 behind · 1 overdue · 3 without dates`: only the counts that need the lead's eye. */
export const attentionLine = (track: RoadmapTrack): string | null => {
  const n = (state: string) => track.phases[state] ?? 0
  const parts = [
    n('overdue') > 0 ? `${n('overdue')} overdue` : null,
    n('behind') > 0 ? `${n('behind')} behind` : null,
    n('no_dates') > 0 ? `${n('no_dates')} without dates` : null,
  ].filter((part): part is string => part !== null)
  return parts.length > 0 ? `Phases: ${parts.join(' · ')}` : null
}
