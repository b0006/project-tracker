import type { ReactNode } from 'react'
import { ConfigProvider } from 'antd'
import enUS from 'antd/locale/en_US'
import ruRU from 'antd/locale/ru_RU'
import { useLanguage } from '@/shared/lib/hooks'
import { translate } from '@/shared/lib/i18n'
import type { TranslationKey } from '@/shared/lib/i18n'
import { LanguageContext } from '../lib/LanguageContext'

interface LanguageProviderProps {
  children: ReactNode
}

export function LanguageProvider({ children }: LanguageProviderProps) {
  const { language, setLanguage } = useLanguage()

  const t = (key: TranslationKey, params?: Record<string, string | number>) =>
    translate(language, key, params)

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      <ConfigProvider locale={language === 'ru' ? ruRU : enUS}>{children}</ConfigProvider>
    </LanguageContext.Provider>
  )
}
