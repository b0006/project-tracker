import { formatTeamDay } from '@/shared/lib/formatTeamDay'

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
 * The day a daily named the ticket as a blocker, as `today` / `yesterday` from the server's team
 * day (`today`, TEAM_TZ), or `Tue, Nov 3` when a longer window reaches further back. Without a
 * server day the raw date is shown.
 */
export const blockerDayLabel = (day: string, today: string | undefined): string =>
  today ? formatTeamDay(day, today) : day
