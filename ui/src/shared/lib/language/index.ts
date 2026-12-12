/**
 * Language re-exports from app/providers/LanguageProvider.
 *
 * FSD note: shared → app import is a known FSD exception for infrastructure
 * hooks. The language context and config live in app (the provider layer) but
 * need to be accessible from all layers. Same pattern as useThemeContext and
 * useAppDispatch.
 */
export { useLanguageContext, LANGUAGE_CONFIGS } from '@/app/providers/LanguageProvider'
export type { LanguageConfig } from '@/app/providers/LanguageProvider'
