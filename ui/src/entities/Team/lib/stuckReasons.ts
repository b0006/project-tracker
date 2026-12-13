import type { Language } from '@/shared/const/languages'
import { formatTeamDay, parseTeamDay } from '@/shared/lib/formatTeamDay'
import { translate } from '@/shared/lib/i18n'

/** The stuck fields a ticket row carries (`TeamTicket` and `StuckTicket`, 05.4-14). */
interface StuckFields {
  reasons?: string[]
  stuck_days: number | null
}

/**
 * Whether a row shows its age reason (`Stuck · N days`, `No status change for N days`), per
 * UI-SPEC U30: when `reasons` includes `"age"`, or when `reasons` is absent or empty (a server
 * before 5.4 sends only `stuck_days`) and `stuck_days` is set. A daily-blocker-only row can carry
 * a `stuck_days` below the threshold (D-14), so it shows no age flag.
 */
export const showsAgeReason = ({ reasons, stuck_days }: StuckFields): boolean => {
  if (stuck_days == null) return false
  if (!reasons || reasons.length === 0) return true
  return reasons.includes('age')
}

/**
 * `today` / `yesterday` when the day is within one team day of `today`, else null: the relation a
 * daily blocker is worded by (`… daily yesterday` against `… daily on Tue, Nov 3`). The sentinels
 * are machine-facing: the day distance is measured from the two `YYYY-MM-DD` inputs directly, so
 * no language ever changes what this returns (the caller words the result itself).
 */
export const relativeDay = (day: string, today: string | undefined): 'today' | 'yesterday' | null => {
  if (!today) return null
  const at = parseTeamDay(day)
  const now = parseTeamDay(today)
  if (!at || !now) return null
  const diff = Math.round((now.getTime() - at.getTime()) / 86_400_000)
  return diff === 0 ? 'today' : diff === 1 ? 'yesterday' : null
}

/**
 * The day a daily named the ticket as a blocker, as `today` / `yesterday` from the server's team
 * day (`today`, TEAM_TZ), or `Tue, Nov 3` when a longer window reaches further back. Without a
 * server day the raw date is shown. The relative words follow `language`; a date stays as the
 * server formats it.
 */
export const blockerDayLabel = (day: string, today: string | undefined, language: Language = 'en'): string => {
  const relative = relativeDay(day, today)
  if (relative === 'today') return translate(language, 'team.today')
  if (relative === 'yesterday') return translate(language, 'team.yesterday')
  return today ? formatTeamDay(day, today, language) : day
}
