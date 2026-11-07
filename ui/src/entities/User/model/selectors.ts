import type { RootState } from '@/app/providers/StoreProvider/store'
import type { User } from './types'

export const selectUser = (s: RootState) => s.auth.user
export const selectIsAuthenticated = (s: RootState) => s.auth.isAuthenticated
export const selectIsInitializing = (s: RootState) => s.auth.isInitializing
export const selectLogoutReason = (s: RootState) => s.auth.logoutReason

// The only place the UI compares role names (UI-SPEC §1). Everything else asks these two.
export const isLeadUser = (u: Pick<User, 'role'>) => u.role === 'lead'
export const selectIsLead = (s: RootState) => !!s.auth.user && isLeadUser(s.auth.user)
