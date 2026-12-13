import type { Language } from '@/shared/const/languages'

/**
 * A server timestamp for the save status and "Submitted …" lines (UI-SPEC "Timestamps"):
 * browser-local, 24-hour: just `16:20` on the same local day as `now`, otherwise
 * `Fri, Nov 13, 16:20` (`пт, 13 нояб., 16:20` in Russian). `timeZone` defaults to the browser's;
 * tests pass one explicitly. The clock digits and the day comparison (the `en-CA` YYYY-MM-DD
 * trick) are data and never change with the language. An unparseable value comes back unchanged.
 */
export const formatTimestamp = (
  iso: string,
  now: Date = new Date(),
  timeZone?: string,
  language: Language = 'en',
): string => {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return iso
  const locale = language === 'ru' ? 'ru-RU' : 'en-US'

  // `en-CA` formats a date as YYYY-MM-DD, which compares local days without any arithmetic.
  const day = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  })
  const time = new Intl.DateTimeFormat('en-US', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(at)
  if (day.format(at) === day.format(now)) return time

  const date = new Intl.DateTimeFormat(locale, {
    timeZone,
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  }).format(at)
  return `${date}, ${time}`
}
