import type { Language } from '@/shared/const/languages'
import type { TranslationKey } from '@/shared/lib/i18n'
import { translate } from '@/shared/lib/i18n'

// Why the plan preview skipped a ticket (UI-SPEC "Skip reason map"). 1:1 with the reasons
// `cycle_service.plan_cycle` returns; the codes themselves are never shown. An unknown reason
// still reads as a plain "Skipped." in the reader's language.
const SKIP_REASON_KEY: Record<string, TranslationKey> = {
  ticket_closed: 'cycles.skip.closed',
  already_in_cycle: 'cycles.skip.alreadyIn',
  not_in_cycle: 'cycles.skip.notIn',
  in_current_cycle: 'cycles.skip.inCurrent',
  not_found: 'cycles.skip.notFound',
}

export const planSkipReasonCopy = (
  reason: string | null | undefined,
  language: Language = 'en',
): string => {
  const key =
    reason && Object.hasOwn(SKIP_REASON_KEY, reason) ? SKIP_REASON_KEY[reason] : 'cycles.skipped'
  return translate(language, key)
}
