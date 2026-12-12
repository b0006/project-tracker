import { memo } from 'react'
import { Radio } from 'antd'
import { useLanguageContext, LANGUAGE_CONFIGS } from '@/shared/lib/language'
import type { Language } from '@/shared/const/languages'

export const LanguageSwitcher = memo(() => {
  const { language, setLanguage } = useLanguageContext()

  return (
    <Radio.Group
      value={language}
      onChange={(e) => setLanguage(e.target.value as Language)}
      optionType="button"
      size="small"
    >
      {LANGUAGE_CONFIGS.map((config) => (
        <Radio.Button key={config.id} value={config.id} aria-label={`Language: ${config.label}`}>
          {config.label}
        </Radio.Button>
      ))}
    </Radio.Group>
  )
})

LanguageSwitcher.displayName = 'LanguageSwitcher'
