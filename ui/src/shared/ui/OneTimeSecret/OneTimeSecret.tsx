import type { ReactNode } from 'react'
import { Alert, App, Button, Space, Typography, theme } from 'antd'
import { CopyOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

interface ExtraCopy {
  label: string
  text: string
  copiedMessage: string
}

interface Props {
  value: string
  label: string
  warningTitle: string
  warningBody: ReactNode
  /** Rendered between the warning and the value, e.g. the username line. */
  details?: ReactNode
  extraCopy?: ExtraCopy
  /** The main copy button. The defaults keep the temporary-password callers unchanged (U17). */
  copyLabel?: string
  copiedMessage?: string
  copyFailedMessage?: string
}

/**
 * Shows a secret that the server returns exactly once (UI-SPEC §3). It has no domain
 * knowledge: the caller passes the value and the copy, and owns the value's lifetime. The
 * value lives in the caller's component state only, never in Redux, the URL or storage.
 * On a clipboard rejection the value stays on screen and selectable.
 */
export const OneTimeSecret = ({
  value,
  label,
  warningTitle,
  warningBody,
  details,
  extraCopy,
  copyLabel,
  copiedMessage,
  copyFailedMessage,
}: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const copyText = copyLabel ?? t('users.copyPassword')
  const copiedText = copiedMessage ?? t('users.passwordCopied')
  const copyFailedText = copyFailedMessage ?? t('users.copyPasswordFailed')

  const copy = async (text: string, copiedToast: string) => {
    try {
      await navigator.clipboard.writeText(text)
      message.success(copiedToast)
    } catch {
      message.error(copyFailedText)
    }
  }

  return (
    <div>
      <Alert type="warning" showIcon title={warningTitle} description={warningBody} />
      {details && <div style={{ marginTop: 16 }}>{details}</div>}
      <div style={{ marginTop: 16, marginBottom: 4 }}>
        <Text>{label}</Text>
      </div>
      <div
        aria-label={label}
        style={{
          width: '100%',
          boxSizing: 'border-box',
          padding: '8px 16px',
          borderRadius: token.borderRadius,
          border: `1px solid ${token.colorBorder}`,
          background: token.colorFillQuaternary,
          fontFamily: token.fontFamilyCode,
          fontSize: token.fontSizeLG,
          lineHeight: token.lineHeightLG,
          fontWeight: 600,
          userSelect: 'all',
          whiteSpace: 'pre-wrap',
          overflowWrap: 'anywhere',
        }}
      >
        {value}
      </div>
      <Space size={8} wrap style={{ marginTop: 8 }}>
        <Button icon={<CopyOutlined />} onClick={() => void copy(value, copiedText)}>
          {copyText}
        </Button>
        {extraCopy && (
          <Button
            icon={<CopyOutlined />}
            onClick={() => void copy(extraCopy.text, extraCopy.copiedMessage)}
          >
            {extraCopy.label}
          </Button>
        )}
      </Space>
    </div>
  )
}
