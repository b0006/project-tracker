import type { ReactNode } from 'react'
import { Alert, App, Button, Space, Typography, theme } from 'antd'
import { CopyOutlined } from '@ant-design/icons'

const { Text } = Typography

const COPY_FAILED = "Couldn't copy. Select the password and copy it by hand."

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
}

/**
 * Shows a secret that the server returns exactly once (UI-SPEC §3). It has no domain
 * knowledge: the caller passes the value and the copy, and owns the value's lifetime. The
 * value lives in the caller's component state only, never in Redux, the URL or storage.
 * On a clipboard rejection the value stays on screen and selectable.
 */
export const OneTimeSecret = ({ value, label, warningTitle, warningBody, details, extraCopy }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()

  const copy = async (text: string, copiedMessage: string) => {
    try {
      await navigator.clipboard.writeText(text)
      message.success(copiedMessage)
    } catch {
      message.error(COPY_FAILED)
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
        <Button icon={<CopyOutlined />} onClick={() => void copy(value, 'Password copied')}>
          Copy password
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
