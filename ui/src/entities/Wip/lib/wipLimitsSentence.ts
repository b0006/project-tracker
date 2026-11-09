import type { TeamSettingsWip } from '../model/types'

type Limits = Pick<TeamSettingsWip, 'person_limit' | 'blocked_extra' | 'review_limit'>

/**
 * The members' read-only line (UI-SPEC "WIP limits control"):
 * `WIP limits: 1 per person (+1 when blocked) · review queue 5`. The blocked part is left out
 * when the extra is 0, so the line never says "+0".
 */
export const wipLimitsSentence = ({ person_limit, blocked_extra, review_limit }: Limits): string => {
  const blocked = blocked_extra > 0 ? ` (+${blocked_extra} when blocked)` : ''
  return `WIP limits: ${person_limit} per person${blocked} · review queue ${review_limit}`
}
