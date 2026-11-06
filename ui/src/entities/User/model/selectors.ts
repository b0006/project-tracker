import type { RootState } from '@/app/providers/StoreProvider/store'

export const selectUser = (s: RootState) => s.auth.user
export const selectIsAuthenticated = (s: RootState) => s.auth.isAuthenticated
export const selectIsInitializing = (s: RootState) => s.auth.isInitializing
