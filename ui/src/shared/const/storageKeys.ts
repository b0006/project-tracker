/**
 * Canonical browser-storage key names. Non-sensitive UI state only.
 * Auth tokens live in memory (see shared/api/tokenManager) — never put secrets here.
 */
export const STORAGE_KEYS = {
  // localStorage: UI preferences.
  theme: 'theme',
  language: 'language',
  sidebarCollapsed: 'sidebarCollapsed',
  // sessionStorage: the address whose confirm-email banner was dismissed this session (U30).
  // Holds only the user's own address; no token, link or code.
  emailBannerDismissed: 'emailBannerDismissed',
} as const

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS]
