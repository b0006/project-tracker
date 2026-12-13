import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

/**
 * A cycle's Monday–Friday range for display (UI-SPEC "Date range format", U18): `Nov 9–13` in
 * one month, `Nov 30 – Dec 4` across months and `Dec 28 – Jan 1` across years (W53), never with a
 * year, because the ISO key already carries it.
 *
 * Under `ru` the same days read `9–13 нояб.` and `30 нояб. – 4 дек.`: the connector templates and
 * the month words follow the language, the named days never do.
 *
 * The inputs are the server's local `first_day` / `last_day` date strings (`YYYY-MM-DD`). They are
 * split by hand and formatted in UTC, so the browser's time zone never shifts a day.
 */

const MONTH = {
  en: new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' }),
  ru: new Intl.DateTimeFormat('ru-RU', { month: 'short', timeZone: 'UTC' }),
}

const DAY_YEAR = {
  en: new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric' }),
  ru: new Intl.DateTimeFormat('ru-RU', { month: 'short', day: 'numeric', year: 'numeric' }),
}

const parseDay = (value: string): Date | null => {
  const parts = value.split('-').map(Number)
  if (parts.length !== 3 || parts.some((n) => !Number.isInteger(n))) return null
  const [y, m, d] = parts
  const date = new Date(Date.UTC(y, m - 1, d))
  return Number.isNaN(date.getTime()) ? null : date
}

export const formatCycleRange = (
  firstDay: string,
  lastDay: string,
  language: Language = 'en',
): string => {
  const start = parseDay(firstDay)
  const end = parseDay(lastDay)
  if (!start || !end) return `${firstDay} – ${lastDay}`
  const sameMonth =
    start.getUTCFullYear() === end.getUTCFullYear() && start.getUTCMonth() === end.getUTCMonth()
  if (sameMonth) {
    return translate(language, 'cycles.rangeSameMonth', {
      month: MONTH[language].format(start),
      start: start.getUTCDate(),
      end: end.getUTCDate(),
    })
  }
  return translate(language, 'cycles.rangeAcrossMonths', {
    startMonth: MONTH[language].format(start),
    start: start.getUTCDate(),
    endMonth: MONTH[language].format(end),
    end: end.getUTCDate(),
  })
}

/**
 * A server timestamp as `Nov 5, 2026` (or `5 нояб. 2026 г.` under `ru`), in the browser's zone the
 * way the closed-cycle and history lines always did. The day and year digits are data; only the
 * month word follows the language.
 */
export const formatCycleDate = (at: Date, language: Language = 'en'): string =>
  DAY_YEAR[language].format(at)
