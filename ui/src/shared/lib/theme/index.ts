/**
 * Theme re-exports from app/providers/ThemeProvider.
 *
 * FSD note: shared → app import is a known FSD exception for infrastructure
 * hooks. ThemeContext and config live in app (the provider layer) but need
 * to be accessible from all layers. Same pattern as useAppDispatch.
 */
export { useThemeContext, THEME_CONFIGS } from '@/app/providers/ThemeProvider'
export type { ThemeConfig, ThemeTokens } from '@/app/providers/ThemeProvider'
