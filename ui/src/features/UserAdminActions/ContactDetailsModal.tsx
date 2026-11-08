import { useRef } from 'react'
import { App, Button, Form, Input, Modal, Space } from 'antd'
import { MailOutlined } from '@ant-design/icons'
import {
  CONTACT_FIELD_OF_CODE,
  contactPatch,
  EMAIL_INVALID,
  EMAIL_MAX,
  emailDiffers,
  isValidTelegram,
  normalizeTelegram,
  TELEGRAM_INVALID,
  usePatchUserMutation,
  type ContactValues,
  type User,
} from '@/entities/User'
import { errorMessage, getErrorCode, useLinkSession } from '@/shared/api'

interface Props {
  user: User
  /** The caller's own row: a different email then needs the current password (D-03). */
  isSelf: boolean
  open: boolean
  onClose: () => void
}

const EMAIL_EXTRA =
  "Saved as unconfirmed, and no email is sent now. It's confirmed the first time they sign in with an email link."
const TELEGRAM_EXTRA = 'Their Telegram username. A leading @ is fine.'

/**
 * The lead's Email and Telegram editor for one Users row (UI-SPEC "Email and Telegram modal",
 * Interaction Contract 9, U24), shaped like GitHubHandleModal. Both fields are optional and use
 * the registration-page rules; only changed fields are sent with `PATCH /users/{id}`, and an
 * emptied one sends null. A lead-set email is saved unconfirmed and no mail goes out (D-02). On
 * the lead's own row a different address asks for the current password, unless the fresh-link
 * window is open (D-03, D-10). Esc and the mask close it unless the request is in flight.
 */
export const ContactDetailsModal = ({ user, isSelf, open, onClose }: Props) => {
  const { message } = App.useApp()
  const [form] = Form.useForm<ContactValues>()
  const [patchUser, { isLoading }] = usePatchUserMutation()
  const linkSession = useLinkSession()
  const submitting = useRef(false)
  const typedEmail = Form.useWatch('email', form)
  const { name } = user
  const needsPassword =
    isSelf && linkSession === null && typedEmail !== undefined && emailDiffers(typedEmail, user.email)

  const handleSave = async () => {
    if (submitting.current) return
    let values: ContactValues
    try {
      values = await form.validateFields()
    } catch {
      return
    }
    const patch = contactPatch(values, user)
    if (Object.keys(patch).length === 0) {
      onClose()
      return
    }
    submitting.current = true
    try {
      await patchUser({ userId: user.id, userPatchRequest: patch }).unwrap()
      message.success(`Contact details saved for ${name}.`)
      onClose()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      const field = code !== undefined && Object.hasOwn(CONTACT_FIELD_OF_CODE, code)
        ? CONTACT_FIELD_OF_CODE[code]
        : undefined
      // A wrong password with no password field (the window closed mid-edit) is a toast.
      if (field && (field !== 'current_password' || needsPassword)) {
        form.setFields([{ name: field, errors: [errorMessage(code)] }])
      } else {
        message.error(errorMessage(code))
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <Modal
      open={open}
      title={`Email and Telegram for ${name}`}
      onCancel={onClose}
      closable={!isLoading}
      mask={{ closable: !isLoading }}
      keyboard={!isLoading}
      destroyOnHidden
      footer={
        <Space size={8}>
          <Button onClick={onClose} disabled={isLoading}>
            Close without saving
          </Button>
          <Button type="primary" loading={isLoading} onClick={() => void handleSave()}>
            Save contact details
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
          label="Email (optional)"
          name="email"
          extra={EMAIL_EXTRA}
          rules={[
            { type: 'email', transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
            { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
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
            label="Current password"
            name="current_password"
            preserve={false}
            extra="Needed to change your email."
            rules={[{ required: true, message: 'Enter your current password.' }]}
          >
            <Input.Password autoComplete="current-password" onPressEnter={() => void handleSave()} />
          </Form.Item>
        )}
        <Form.Item
          label="Telegram (optional)"
          name="telegram_handle"
          extra={TELEGRAM_EXTRA}
          rules={[
            {
              validator: (_, value: string | undefined) => {
                const handle = normalizeTelegram(value)
                // The saved handle passes as-is, so an old value never blocks saving the email.
                if (handle === null || handle === (user.telegram_handle ?? null) || isValidTelegram(handle)) {
                  return Promise.resolve()
                }
                return Promise.reject(new Error(TELEGRAM_INVALID))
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
