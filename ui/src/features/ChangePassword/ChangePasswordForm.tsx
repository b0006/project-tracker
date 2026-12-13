import { useEffect, useRef, useState, type Ref } from 'react'
import { App, Button, Form, Input, type InputRef } from 'antd'
import { setUser, useChangePasswordMutation } from '@/entities/User'
import { errorMessage, getErrorCode, setAccessToken } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'

type Mode = 'forced' | 'settings'

interface Props {
  mode: Mode
  username: string
  onSuccess?: () => void
  /**
   * The fresh-link window is open (D-10): the current or temporary password is not asked for and
   * not sent. Display only; the server still decides.
   */
  currentOptional?: boolean
  /** The New password input, for a page that moves the focus there (Settings `#password`). */
  newPasswordRef?: Ref<InputRef>
}

interface Values {
  current_password?: string
  new_password: string
  confirm_password: string
}

// UI-SPEC "Forced change-password page" and "Settings › Change password card". The two modes
// differ only in wording and size; the rules and the error map are the same.
interface Copy {
  currentLabel: string
  currentRequired: string
  newExtra: string
  reused: string
  sessionEnded: string
  submit: string
}

const MIN_LENGTH = 10
// The schema limit (ChangePasswordRequest max_length); the input stops there, so no copy.
const MAX_LENGTH = 200

// Server codes that belong under a field; anything else is a toast.
const CODE_FIELD: Record<string, keyof Values> = {
  invalid_current_password: 'current_password',
  password_too_short: 'new_password',
  password_too_long: 'new_password',
  password_matches_username: 'new_password',
  password_reused: 'new_password',
}

/**
 * Change your own password with the current (or temporary) one (D-12, D-13), or without it inside
 * the fresh-link window (`currentOptional`, D-10). On success the server returns a fresh access
 * token for this session and revokes every other one, so the token is swapped in here and the
 * user stays signed in. A wrong current password is a 400, which the base query never treats as
 * a dead session.
 */
export const ChangePasswordForm = ({
  mode,
  username,
  onSuccess,
  currentOptional = false,
  newPasswordRef,
}: Props) => {
  const { message } = App.useApp()
  const dispatch = useAppDispatch()
  const [changePassword, { isLoading }] = useChangePasswordMutation()
  const [form] = Form.useForm<Values>()
  const { language, t } = useLanguageContext()
  const forced = mode === 'forced'
  const copy: Copy = forced
    ? {
        currentLabel: t('password.temporaryPassword'),
        currentRequired: t('password.temporaryPasswordRequired'),
        newExtra: t('password.newExtraTemporary'),
        reused: t('password.reusedTemporary'),
        sessionEnded: t('password.sessionEndedTemporary'),
        submit: t('password.setPassword'),
      }
    : {
        currentLabel: t('password.currentPassword'),
        currentRequired: t('password.currentPasswordRequired'),
        newExtra: t('password.newExtraCurrent'),
        reused: t('password.reusedCurrent'),
        sessionEnded: t('password.sessionEndedCurrent'),
        submit: t('password.changePassword'),
      }
  // The server answered invalid_current_password to a save without it: the window closed in
  // between (UI-SPEC Interaction Contract 4). From then on the field is asked for again.
  const [sessionEnded, setSessionEnded] = useState(false)
  const askCurrent = !currentOptional || sessionEnded

  // The field mounts on the render after the refusal; its error is set once it exists.
  useEffect(() => {
    if (sessionEnded) form.setFields([{ name: 'current_password', errors: [copy.sessionEnded] }])
  }, [sessionEnded, form, copy.sessionEnded])

  // A second submit while the request runs does nothing. `loading` arrives a render or two late,
  // and a second change would go out on the session the first one just rotated.
  const inFlight = useRef(false)

  const handleFinish = async (values: Values) => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      const req = changePassword({
        // Inside the fresh-link window the request carries no current_password at all.
        changePasswordRequest: askCurrent
          ? { current_password: values.current_password, new_password: values.new_password }
          : { new_password: values.new_password },
      })
      // Drop both passwords and the new access token from the mutation cache once read, success
      // or failure. Settings keeps this form mounted, so the hook would otherwise hold them.
      const res = await req.unwrap().finally(() => req.reset())
      setAccessToken(res.access_token)
      dispatch(setUser(res.user))
      form.resetFields()
      onSuccess?.()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      const field = code !== undefined && Object.hasOwn(CODE_FIELD, code) ? CODE_FIELD[code] : undefined
      if (code === 'invalid_current_password' && !askCurrent) {
        setSessionEnded(true)
      } else if (field) {
        const text = code === 'password_reused' ? copy.reused : errorMessage(code, language)
        form.setFields([{ name: field, errors: [text] }])
      } else {
        message.error(errorMessage(code, language))
      }
    } finally {
      inFlight.current = false
    }
  }

  return (
    <Form<Values>
      form={form}
      layout="vertical"
      size={forced ? 'large' : undefined}
      onFinish={handleFinish}
      style={forced ? undefined : { maxWidth: 480 }}
    >
      {askCurrent && (
        <Form.Item
          label={copy.currentLabel}
          name="current_password"
          rules={[{ required: true, message: copy.currentRequired }]}
        >
          <Input.Password autoComplete="current-password" maxLength={MAX_LENGTH} autoFocus={forced} />
        </Form.Item>
      )}
      <Form.Item
        label={t('password.newPassword')}
        name="new_password"
        extra={askCurrent ? copy.newExtra : t('password.newExtraLink')}
        dependencies={['current_password']}
        // D-13 order: required, length, not the username, not the current password. Stop at
        // the first failure so only one message shows.
        validateFirst
        rules={[
          { required: true, message: t('password.newPasswordRequired') },
          { min: MIN_LENGTH, message: t('password.minLength') },
          {
            validator: (_, value: string | undefined) =>
              value && value.toLowerCase() === username.toLowerCase()
                ? Promise.reject(new Error(t('password.matchesUsername')))
                : Promise.resolve(),
          },
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) =>
              value && value === getFieldValue('current_password')
                ? Promise.reject(new Error(copy.reused))
                : Promise.resolve(),
          }),
        ]}
      >
        <Input.Password
          ref={newPasswordRef}
          autoComplete="new-password"
          maxLength={MAX_LENGTH}
          autoFocus={forced && !askCurrent}
        />
      </Form.Item>
      <Form.Item
        label={t('password.confirmPassword')}
        name="confirm_password"
        dependencies={['new_password']}
        rules={[
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) =>
              (value ?? '') === (getFieldValue('new_password') ?? '')
                ? Promise.resolve()
                : Promise.reject(new Error(t('password.mismatch'))),
          }),
        ]}
      >
        <Input.Password autoComplete="new-password" maxLength={MAX_LENGTH} />
      </Form.Item>
      <Form.Item style={{ marginBottom: forced ? 8 : 0 }}>
        <Button type="primary" htmlType="submit" block={forced} loading={isLoading}>
          {copy.submit}
        </Button>
      </Form.Item>
    </Form>
  )
}
