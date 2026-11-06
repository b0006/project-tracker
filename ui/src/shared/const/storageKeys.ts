/**
 * Canonical localStorage key names. Non-sensitive UI preference state only.
 * Auth tokens live in memory (see shared/api/tokenManager) — never put secrets here.
 */
export const STORAGE_KEYS = {
  theme: 'theme',
  sidebarCollapsed: 'sidebarCollapsed',
} as const

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS]
