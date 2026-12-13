import { useEffect, useRef, useState } from 'react'
import { App, Button, Form, Input, Modal, Space } from 'antd'
import { MailOutlined } from '@ant-design/icons'
import {
  CONTACT_FIELD_OF_CODE,
  contactPatch,
  EMAIL_MAX,
  emailDiffers,
  isValidTelegram,
  normalizeTelegram,
  usePatchUserMutation,
  type ContactValues,
  type User,
} from '@/entities/User'
import { errorMessage, getErrorCode, useLinkSession } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  user: User
  /** The caller's own row: a different email then needs the current password (D-03). */
  isSelf: boolean
  open: boolean
  onClose: () => void
}

/**
 * The lead's Email and Telegram editor for one Users row (UI-SPEC "Email and Telegram modal",
 * Interaction Contract 9, U24), shaped like GitHubHandleModal. Both fields are optional and use
 * the registration-page rules; only changed fields are sent with `PATCH /users/{id}`, and an
 * emptied one sends null. A lead-set email is saved unconfirmed and no mail goes out (D-02). On
 * the lead's own row a different address asks for the current password, unless the fresh-link
 * window is open (D-03, D-10), and the server mails a confirmation link, as from Settings. Esc and the mask close it unless the request is in flight.
 */
export const ContactDetailsModal = ({ user, isSelf, open, onClose }: Props) => {
  const { language, t } = useLanguageContext()
  const sessionEnded = t('profile.sessionEnded')
  const { message } = App.useApp()
  const [form] = Form.useForm<ContactValues>()
  const [patchUser, { isLoading }] = usePatchUserMutation()
  const linkSession = useLinkSession()
  const submitting = useRef(false)
  const typedEmail = Form.useWatch('email', form)
  const { name } = user
  // The server asked for the current password the UI left out: its window closed before ours
  // (clock skew, a request at the boundary). From then on the field is asked for.
  const [windowEnded, setWindowEnded] = useState(false)
  const linkOpen = linkSession !== null && !windowEnded
  const needsPassword =
    isSelf && !linkOpen && typedEmail !== undefined && emailDiffers(typedEmail, user.email)

  // The field mounts on the render after the refusal; its error is set once it exists.
  useEffect(() => {
    if (windowEnded) form.setFields([{ name: 'current_password', errors: [sessionEnded] }])
  }, [windowEnded, form, sessionEnded])

  const handleSave = async () => {
    if (submitting.current) return
    // Taken before validation: two Enters (or Enter and a click) never both get past it.
    submitting.current = true
    try {
      // A failed validation already shows its field errors; it is not an error to report.
      const values = await form.validateFields().catch(() => null)
      if (!values) return
      const patch = contactPatch(values, user)
      if (Object.keys(patch).length === 0) {
        onClose()
        return
      }
      await patchUser({ userId: user.id, userPatchRequest: patch }).unwrap()
      const newAddress = isSelf && patch.email && emailDiffers(patch.email, user.email) ? patch.email : null
      message.success(
        newAddress ? t('users.contactSavedSelf', { email: newAddress }) : t('users.contactSaved', { name }),
      )
      onClose()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      const field = code !== undefined && Object.hasOwn(CONTACT_FIELD_OF_CODE, code)
        ? CONTACT_FIELD_OF_CODE[code]
        : undefined
      if (field === 'current_password' && isSelf && linkOpen) {
        // No password field yet: the server's window closed first, so the field appears.
        setWindowEnded(true)
      } else if (field && (field !== 'current_password' || needsPassword)) {
        form.setFields([{ name: field, errors: [errorMessage(code, language)] }])
      } else {
        message.error(errorMessage(code, language))
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <Modal
      open={open}
      title={t('users.contactTitle', { name })}
      onCancel={onClose}
      closable={!isLoading}
      mask={{ closable: !isLoading }}
      keyboard={!isLoading}
      destroyOnHidden
      footer={
        <Space size={8}>
          <Button onClick={onClose} disabled={isLoading}>
            {t('users.closeNoSave')}
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void handleSave()}>
            {t('users.saveContacts')}
          </Button>
        </Space>
      }
    >
      <Form
        form={form}
        name={`contact-details-${user.id}`}
        layout="vertical"
        preserve={false}
        initialValues={{ email: user.email ?? '', telegram_handle: user.telegram_handle ?? '' }}
      >
        <Form.Item
          label={t('users.emailOptional')}
          name="email"
          extra={isSelf ? t('users.selfEmailExtra') : t('users.leadEmailExtra')}
          rules={[
            { type: 'email', transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
            { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
          ]}
        >
          <Input
            autoFocus
            prefix={<MailOutlined />}
            type="email"
            autoComplete="off"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSave()}
          />
        </Form.Item>
        {needsPassword && (
          // preserve={false}: once the field goes, the password leaves the form store too.
          <Form.Item
            label={t('profile.currentPassword')}
            name="current_password"
            preserve={false}
            extra={t('profile.currentPasswordExtra')}
            rules={[{ required: true, message: t('profile.currentPasswordRequired') }]}
          >
            <Input.Password autoComplete="current-password" onPressEnter={() => void handleSave()} />
          </Form.Item>
        )}
        <Form.Item
          label={t('users.telegramOptional')}
          name="telegram_handle"
          extra={t('users.telegramExtra')}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const handle = normalizeTelegram(value)
                // The saved handle passes as-is, so an old value never blocks saving the email.
                if (handle === null || handle === (user.telegram_handle ?? null) || isValidTelegram(handle)) {
                  return Promise.resolve()
                }
                return Promise.reject(new Error(t('profile.telegramInvalid')))
              },
            },
          ]}
        >
          <Input
            placeholder="@ivan_petrov"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            onPressEnter={() => void handleSave()}
          />
        </Form.Item>
      </Form>
    </Modal>
  )
}
