import type { RootState } from '@/app/providers/StoreProvider/store'
import type { User } from './types'

export const selectUser = (s: RootState) => s.auth.user
export const selectIsAuthenticated = (s: RootState) => s.auth.isAuthenticated
export const selectIsInitializing = (s: RootState) => s.auth.isInitializing
export const selectLogoutReason = (s: RootState) => s.auth.logoutReason

// The only place the UI compares role names or reads `can_assign` to decide a capability
// (UI-SPEC §1). Everything else asks these helpers.
export const isLeadUser = (u: Pick<User, 'role'>) => u.role === 'lead'
export const selectIsLead = (s: RootState) => !!s.auth.user && isLeadUser(s.auth.user)

// Who may assign tickets to other people: an active lead or an active sub-lead (D-01). A missing
// `can_assign` (a cached /auth/me from before the field) counts as false; the server is the guard.
export const canAssignOthers = (u: Pick<User, 'role' | 'is_active' | 'can_assign'>) =>
  u.is_active && (isLeadUser(u) || u.can_assign === true)

// Display only: a member with the flag reads `sub-lead`, active or deactivated, so reactivation
// restores what the lead sees. A lead with the flag is just a lead.
export const isSubLead = (u: Pick<User, 'role' | 'can_assign'>) =>
  !isLeadUser(u) && u.can_assign === true

export const selectCanAssignOthers = (s: RootState) =>
  !!s.auth.user && canAssignOthers(s.auth.user)
