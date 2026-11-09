import type { User } from '@/entities/User'

/** The extra of a zone field whose list failed to load (UI-SPEC "Time zone picker"). */
export const ZONE_LIST_FAILED = "Couldn't load the time zones. Reload the page to pick one."

/** The profile form's zone value: null for the team default (`timezone_is_default`), else the
 * saved name. A user row without zone fields (an old server) reads as the default. */
export const profileZoneOf = (user: Partial<Pick<User, 'timezone' | 'timezone_is_default'>>): string | null =>
  user.timezone_is_default || !user.timezone ? null : user.timezone
