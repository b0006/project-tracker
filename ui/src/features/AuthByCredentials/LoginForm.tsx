import { useRef, useState } from 'react'
import { Alert, Button, Divider, Form, Input, type AlertProps } from 'antd'
import { MailOutlined } from '@ant-design/icons'
import { useNavigate, useLocation } from 'react-router-dom'
import { startSession, useLoginMutation } from '@/entities/User'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getRouteRoot } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import type { Language } from '@/shared/const/languages'
import type { TranslationKey } from '@/shared/lib/i18n'

interface LocationState {
  from?: { pathname?: string; search?: string }
}

type LoginError = Pick<AlertProps, 'type' | 'title' | 'description'>

type T = (key: TranslationKey, params?: Record<string, string | number>) => string

// UI-SPEC "Login page: logout reasons and errors". The server only says the account is
// deactivated after a correct password (D19), so that case is a warning, not a credentials error.
// The error-code copy (`errorMessage`) is the shared map's; this adds only the deactivated lines.
const toLoginError = (e: unknown, t: T, language: Language): LoginError => {
  const code = getErrorCode(e)
  // A schema 422 on the password (over 200 characters): no account has such a password, so it is
  // the ordinary credentials line, never a new-password length rule.
  if (code === 'password_too_long' || code === 'password_too_short') {
    return { type: 'error', title: errorMessage('invalid_credentials', language) }
  }
  if (code === 'account_deactivated') {
    return {
      type: 'warning',
      title: t('auth.deactivatedTitle'),
      description: t('auth.deactivatedBody'),
    }
  }
  return { type: 'error', title: errorMessage(code, language) }
}

interface LoginFormProps {
  /** `GET /auth/options` → `email_login`; undefined while it loads or when it failed. */
  emailLogin?: boolean
  initialIdentifier?: string
  /** "Sign in by email link", with the identifier typed so far. */
  onEmailLink?: (identifier: string) => void
  /** "Forgot password?" while email sign-in is on, with the identifier typed so far. */
  onForgot?: (identifier: string) => void
}

export const LoginForm = ({
  emailLogin,
  initialIdentifier,
  onEmailLink,
  onForgot,
}: LoginFormProps) => {
  const { language, t } = useLanguageContext()
  const [login, { isLoading }] = useLoginMutation()
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const [form] = Form.useForm<{ username: string; password: string }>()
  const [error, setError] = useState<LoginError | null>(null)
  // Without email sign-in (off, or the options never answered) the lead's one-time link is the
  // way back in (D-11, U5).
  const [showLeadHint, setShowLeadHint] = useState(false)

  const identifier = () => String(form.getFieldValue('username') ?? '').trim()

  const handleForgot = () => {
    if (emailLogin === true) onForgot?.(identifier())
    else setShowLeadHint(true)
  }

  // A second Enter while the sign-in runs does nothing: `loading` arrives a render or two late, and
  // a second request would open a second session and count twice against the rate limit.
  const inFlight = useRef(false)

  const handleFinish = async (values: { username: string; password: string }) => {
    if (inFlight.current) return
    inFlight.current = true
    setError(null)
    try {
      // Trim only: the identifier is a username or an email (D-05), with no charset or case rule,
      // so legacy usernames keep working and the server matches case-insensitively (SEC-06).
      const req = login({
        loginRequest: { username: values.username.trim(), password: values.password },
      })
      // Drop the request (password) and the result (access token) from the mutation cache once
      // read, success or failure: the token lives in memory only (tokenManager).
      const res = await req.unwrap().finally(() => req.reset())
      startSession(dispatch, res)
      const from = (location.state as LocationState | null)?.from
      navigate(from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteRoot(), {
        replace: true,
      })
    } catch (e: unknown) {
      setError(toLoginError(e, t, language))
    } finally {
      inFlight.current = false
    }
  }

  return (
    <Form
      form={form}
      layout="vertical"
      onFinish={handleFinish}
      autoComplete="on"
      initialValues={{ username: initialIdentifier ?? '' }}
    >
      {error && <Alert {...error} showIcon={error.type === 'warning'} style={{ marginBottom: 16 }} />}
      <Form.Item
        label={t('auth.identifierLabel')}
        name="username"
        rules={[{ required: true, whitespace: true, message: t('auth.identifierRequired') }]}
      >
        <Input
          size="large"
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          autoFocus
        />
      </Form.Item>
      {/* The link sits on the label row but outside the <label>, so the field's name stays
          "Password" (UI-SPEC "Password step"). */}
      <div style={{ position: 'relative' }}>
        <Form.Item
          label={t('auth.passwordLabel')}
          name="password"
          rules={[{ required: true, message: t('auth.passwordRequired') }]}
          extra={showLeadHint && emailLogin !== true ? t('auth.leadLinkHint') : undefined}
        >
          <Input.Password size="large" autoComplete="current-password" />
        </Form.Item>
        <Button
          type="link"
          onClick={handleForgot}
          style={{ position: 'absolute', top: 0, right: 0, padding: 0, height: 'auto' }}
        >
          {t('auth.forgotPassword')}
        </Button>
      </div>
      <Form.Item>
        <Button type="primary" htmlType="submit" size="large" block loading={isLoading}>
          {t('auth.signIn')}
        </Button>
      </Form.Item>
      {emailLogin === true && (
        <>
          <Divider plain>{t('auth.or')}</Divider>
          <Button size="large" block icon={<MailOutlined />} onClick={() => onEmailLink?.(identifier())}>
            {t('auth.signInByEmailLink')}
          </Button>
        </>
      )}
    </Form>
  )
}
