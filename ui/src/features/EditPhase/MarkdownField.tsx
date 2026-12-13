import { useState } from 'react'
import { Flex, Input, Segmented, Typography, theme } from 'antd'
import { useLanguageContext } from '@/shared/lib/language'
import { Markdown } from '@/shared/ui/Markdown'

const { Text } = Typography

type Tab = 'write' | 'preview'

interface Props {
  /** Set by Form.Item, so the field label points at the text area. */
  id?: string
  value?: string
  onChange?: (value: string) => void
  /** The field's name for the Write / Preview switch and the preview region. */
  label: string
  minRows: number
  placeholder?: string
}

/**
 * Goal and Notes (UI-SPEC U16): a plain text area with a Write / Preview switch. The preview
 * renders only through the sanitised shared `Markdown` (T-05.2-28). Phase text needs no mentions
 * or uploads, so the editor does not use `MarkdownEditor`.
 */
export const MarkdownField = ({ id, value = '', onChange, label, minRows, placeholder }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const [tab, setTab] = useState<Tab>('write')
  return (
    <Flex vertical gap={8} style={{ minWidth: 0 }}>
      <Segmented<Tab>
        aria-label={t('phase.writePreviewAria', { label })}
        value={tab}
        onChange={setTab}
        options={[
          { label: t('phase.tabWrite'), value: 'write' },
          { label: t('phase.tabPreview'), value: 'preview' },
        ]}
        style={{ alignSelf: 'flex-start' }}
      />
      {tab === 'write' ? (
        <Input.TextArea
          id={id}
          value={value}
          onChange={(e) => onChange?.(e.target.value)}
          autoSize={{ minRows, maxRows: 12 }}
          placeholder={placeholder}
        />
      ) : (
        <div
          role="region"
          aria-label={t('phase.previewAria', { label })}
          style={{
            minWidth: 0,
            overflowWrap: 'anywhere',
            padding: '4px 0',
            borderBottom: `1px solid ${token.colorBorderSecondary}`,
          }}
        >
          {value.trim() ? (
            <Markdown>{value}</Markdown>
          ) : (
            <Text type="secondary">{t('phase.nothingToPreview')}</Text>
          )}
        </div>
      )}
    </Flex>
  )
}
