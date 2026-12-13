import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { counted } from '@/shared/lib/i18n/plural'

const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

const DAY_COUNT = { one: 'day', ruOne: 'день', ruFew: 'дня', ruMany: 'дней' } as const

/**
 * A server age in seconds as text (UI-SPEC U24): `4 s ago`, `3 min ago`, `2 h ago`, `1 day ago`,
 * `3 days ago`; in Russian `4 с назад`, `3 мин назад`, `2 ч назад`, `1 день назад`, `3 дня назад`.
 * Each unit is rounded down, so 59.9 s is still `59 s ago` and 60 s is `1 min ago`.
 * The age is always the server's number; this never reads the browser's clock.
 * A negative age (a heartbeat a little in the future) reads as `0 s ago`; NaN or Infinity
 * cannot be a real age and comes back as `a while ago`, never a throw.
 */
export const formatAge = (seconds: number, language: Language = 'en'): string => {
  if (!Number.isFinite(seconds)) return translate(language, 'common.aWhileAgo')
  const s = Math.max(0, Math.floor(seconds))
  if (s < MINUTE) return translate(language, 'common.agoSeconds', { n: s })
  if (s < HOUR) return translate(language, 'common.agoMinutes', { n: Math.floor(s / MINUTE) })
  if (s < DAY) return translate(language, 'common.agoHours', { n: Math.floor(s / HOUR) })
  return translate(language, 'common.agoDays', {
    count: counted(Math.floor(s / DAY), language, DAY_COUNT),
  })
}
