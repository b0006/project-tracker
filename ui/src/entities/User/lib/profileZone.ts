import type { User } from '../model/types'

/**
 * A zone field's value for a user (Settings → Profile, the Users page Time zone modal): null for
 * the team default (`timezone_is_default`), else the saved name. A user row without zone fields
 * (an old server) reads as the default. Moved here from features/EditProfile (07-04) so both
 * features share it.
 */
export const profileZoneOf = (user: Partial<Pick<User, 'timezone' | 'timezone_is_default'>>): string | null =>
  user.timezone_is_default || !user.timezone ? null : user.timezone
