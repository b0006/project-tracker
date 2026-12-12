import type { ReactNode } from 'react'
import { Form, Input, Space, Tag, theme } from 'antd'
import { CheckCircleOutlined, MailOutlined } from '@ant-design/icons'
import {
  EMAIL_MAX,
  emailDiffers,
  normalizeTelegram,
  TELEGRAM_RE,
  type ContactValues,
  type User,
} from '@/entities/User'
import { useLanguageContext } from '@/shared/lib/language'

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
  const { t } = useLanguageContext()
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
        <span>{t('profile.emailConfirmed')}</span>
      </Space>
    )
  } else if (me.email) {
    stateLine = (
      <Space size={4} align="center" wrap style={lineStyle}>
        <Tag color="warning">{t('profile.emailUnconfirmed')}</Tag>
        <span>{t('profile.emailSentLine')}</span>
        {resendSlot}
      </Space>
    )
  } else {
    stateLine = <span style={lineStyle}>{t('profile.emailHint')}</span>
  }

  return (
    <>
      <Form.Item
        label={t('profile.email')}
        name="email"
        extra={<div style={{ marginTop: token.marginXS }}>{stateLine}</div>}
        rules={[
          { type: 'email', transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
          { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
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
          label={t('profile.currentPassword')}
          name="current_password"
          preserve={false}
          extra={t('profile.currentPasswordExtra')}
          rules={[{ required: true, message: t('profile.currentPasswordRequired') }]}
        >
          <Input.Password autoComplete="current-password" />
        </Form.Item>
      )}
      <Form.Item
        label={t('profile.telegram')}
        name="telegram_handle"
        extra={t('profile.telegramExtra')}
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeTelegram(value)
              if (handle === null || handle === (me.telegram_handle ?? null) || TELEGRAM_RE.test(handle)) {
                return Promise.resolve()
              }
              return Promise.reject(new Error(t('profile.telegramInvalid')))
            },
          },
        ]}
      >
        <Input placeholder="@ivan_petrov" autoCapitalize="none" autoCorrect="off" spellCheck={false} />
      </Form.Item>
    </>
  )
}
