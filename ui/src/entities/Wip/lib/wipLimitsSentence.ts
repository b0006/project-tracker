import { translate } from '@/shared/lib/i18n'
import type { Language } from '@/shared/const/languages'
import type { TeamSettingsWip } from '../model/types'

type Limits = Pick<TeamSettingsWip, 'person_limit' | 'blocked_extra' | 'review_limit'>

/**
 * The members' read-only line (UI-SPEC "WIP limits control"):
 * `WIP limits: 1 per person (+1 when blocked) · review queue 5`. The blocked part is left out
 * when the extra is 0, so the line never says "+0".
 */
export const wipLimitsSentence = (
  { person_limit, blocked_extra, review_limit }: Limits,
  language: Language = 'en',
): string => {
  if (blocked_extra > 0) {
    return translate(language, 'wip.limitsWithBlocked', {
      person: person_limit,
      blocked: blocked_extra,
      review: review_limit,
    })
  }
  return translate(language, 'wip.limitsWithoutBlocked', {
    person: person_limit,
    review: review_limit,
  })
}
