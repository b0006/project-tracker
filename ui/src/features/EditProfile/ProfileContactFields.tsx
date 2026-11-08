import type { ReactNode } from 'react'
import { Form, Input, Space, Tag, theme } from 'antd'
import { CheckCircleOutlined, MailOutlined } from '@ant-design/icons'
import type { User } from '@/entities/User'
import {
  EMAIL_INVALID,
  EMAIL_MAX,
  emailDiffers,
  normalizeTelegram,
  TELEGRAM_INVALID,
  TELEGRAM_RE,
  type ContactValues,
} from './contactPatch'

interface ProfileContactFieldsProps {
  /** The saved account: the email state line reads it, never the typed value. */
  me: User
  /** The fresh-link window is open (D-10): an email change needs no current password then. */
  linkWindowOpen: boolean
  /** The resend action for an unconfirmed address, passed in by the page (features never import features). */
  resendSlot: ReactNode
}

/**
 * Email, Current password (only for a different address outside the fresh-link window), and
 * Telegram, rendered inside the parent Profile `Form` (UI-SPEC "Profile card", U31). Under the
 * email field, a line shows the saved address's state: Confirmed, unconfirmed with the resend
 * slot, or the hint to add one.
 */
export const ProfileContactFields = ({ me, linkWindowOpen, resendSlot }: ProfileContactFieldsProps) => {
  const { token } = theme.useToken()
  const form = Form.useFormInstance<ContactValues>()
  // Undefined until the page seeds the field: the saved value counts then, so nothing flashes.
  const typedEmail = Form.useWatch('email', form)
  const needsPassword =
    typedEmail !== undefined && emailDiffers(typedEmail, me.email) && !linkWindowOpen

  const lineStyle = { fontSize: token.fontSizeSM }
  let stateLine: ReactNode
  if (me.email && me.email_verified) {
    stateLine = (
      <Space size={4} align="center" style={lineStyle}>
        <CheckCircleOutlined style={{ color: token.colorSuccess }} aria-hidden />
        <span>Confirmed</span>
      </Space>
    )
  } else if (me.email) {
    stateLine = (
      <Space size={4} align="center" wrap style={lineStyle}>
        <Tag color="warning">unconfirmed</Tag>
        <span>We sent a confirmation link to this address.</span>
        {resendSlot}
      </Space>
    )
  } else {
    stateLine = <span style={lineStyle}>Add an email to sign in with it and to get sign-in links.</span>
  }

  return (
    <>
      <Form.Item
        label="Email"
        name="email"
        extra={<div style={{ marginTop: token.marginXS }}>{stateLine}</div>}
        rules={[
          { type: 'email', transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
          { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
        ]}
      >
        <Input
          prefix={<MailOutlined />}
          type="email"
          autoComplete="email"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
      </Form.Item>
      {needsPassword && (
        // preserve={false}: once the field goes (address back to the saved one, or saved), the
        // password leaves the form store too (T-05.1-49).
        <Form.Item
          label="Current password"
          name="current_password"
          preserve={false}
          extra="Needed to change your email."
          rules={[{ required: true, message: 'Enter your current password.' }]}
        >
          <Input.Password autoComplete="current-password" />
        </Form.Item>
      )}
      <Form.Item
        label="Telegram"
        name="telegram_handle"
        extra="Your Telegram username. A leading @ is fine."
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeTelegram(value)
              if (handle === null || handle === (me.telegram_handle ?? null) || TELEGRAM_RE.test(handle)) {
                return Promise.resolve()
              }
              return Promise.reject(new Error(TELEGRAM_INVALID))
            },
          },
        ]}
      >
        <Input placeholder="@ivan_petrov" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
      </Form.Item>
    </>
  )
}
