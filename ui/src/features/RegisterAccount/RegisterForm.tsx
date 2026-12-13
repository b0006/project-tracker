import { useEffect, useRef, useState } from 'react'
import { Alert, App, Button, Form, Input, Space, Typography, theme } from 'antd'
import { GithubOutlined, MailOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  EMAIL_MAX,
  isValidTelegram,
  normalizeTelegram,
  startSession,
  useRegisterMutation,
} from '@/entities/User'
import { useMinuteClock } from '@/entities/Daily'
import { isValidGithubHandle, normalizeGithubHandle } from '@/entities/GitHub'
import { TimeZoneNowLine, TimeZoneSelect, useTimeZoneOptions } from '@/entities/TimeZone'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import { getRouteLogin } from '@/shared/const/router'
import { teamZoneLabel, zoneOffsetLabel } from '@/shared/lib/timeZone'

const { Text } = Typography

interface FormValues {
  github_login: string
  username: string
  name: string
  email: string
  password: string
  confirm_password: string
  telegram_handle: string
  /** An IANA name, or null for the team default (D-03, U44). */
  timezone: string | null
}

// The server's rules (registration_service.validate), mirrored for early feedback only.
const USERNAME_RE = /^[A-Za-z0-9._-]{2,32}$/
const NAME_MAX = 200
const PASSWORD_MIN = 10
// The schema limit (RegisterRequest max_length); the input stops there.
const PASSWORD_MAX = 200

const reject = (text: string) => Promise.reject(new Error(text))

// Server codes that belong under a field (Interaction Contract 5). `github_account_taken` is not
// here: it needs a Sign in link, so it renders through the GitHub field's controlled help.
// Everything else (registration_unavailable, rate_limited, unknown) is the form-level Alert.
const FIELD_OF_CODE: Record<string, keyof FormValues> = {
  not_org_member: 'github_login',
  github_login_invalid: 'github_login',
  username_taken: 'username',
  username_invalid: 'username',
  email_taken: 'email',
  email_invalid: 'email',
  telegram_taken: 'telegram_handle',
  telegram_invalid: 'telegram_handle',
  password_too_short: 'password',
  password_too_long: 'password',
  password_matches_username: 'password',
  invalid_timezone: 'timezone',
}

interface RegisterFormProps {
  /** Called once the session is written and the welcome toast is up. */
  onRegistered: () => void
}

/**
 * The /group12 registration form (UI-SPEC Interaction Contract 5). The GitHub username comes
 * first: the server checks org membership with GitHub before it answers. The password lives in
 * form state only; the mutation result is read once and dropped from the cache.
 */
export const RegisterForm = ({ onRegistered }: RegisterFormProps) => {
  const { language, t } = useLanguageContext()
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const dispatch = useAppDispatch()
  const [form] = Form.useForm<FormValues>()
  const [register, { isLoading }] = useRegisterMutation()
  const submitting = useRef(false)
  // Blur-only until the first press of Create account, then blur and change (U14), so a shown
  // error clears as soon as the value is fixed.
  const [submitted, setSubmitted] = useState(false)
  // The form-level Alert; `seq` refocuses it even when the same line comes back.
  const [formError, setFormError] = useState<{ text: string; seq: number } | null>(null)
  const alertRef = useRef<HTMLDivElement>(null)
  // github_account_taken: the D-29 line plus a Sign in link, cleared by any change of the field.
  const [githubTaken, setGithubTaken] = useState(false)

  useEffect(() => {
    if (formError) alertRef.current?.focus()
  }, [formError])

  // Time zone (D-03, U44): the browser's own zone when the server lists it, else empty (the team
  // default). Set once, when the list arrives, and never over a zone the newcomer already picked.
  // Nothing is guessed from the browser language.
  const zoneValue = (Form.useWatch('timezone', form) as string | null | undefined) ?? null
  const { failed: zonesFailed, teamTimezone, deviceZone } = useTimeZoneOptions({ value: zoneValue })
  const now = useMinuteClock()
  const zonePrefilled = useRef(false)
  useEffect(() => {
    if (zonePrefilled.current || teamTimezone === undefined) return
    zonePrefilled.current = true
    if (deviceZone && !form.isFieldTouched('timezone') && !form.getFieldValue('timezone')) {
      form.setFieldValue('timezone', deviceZone)
    }
  }, [form, teamTimezone, deviceZone])
  const shownZone = zoneValue ?? teamTimezone ?? null

  const focusField = (name: keyof FormValues) => {
    ;(form.getFieldInstance(name) as { focus?: () => void } | undefined)?.focus?.()
  }

  const handleFinish = async (values: FormValues) => {
    if (submitting.current) return
    submitting.current = true
    setSubmitted(true)
    setFormError(null)
    setGithubTaken(false)
    try {
      // Exactly the seven fields the server takes: never confirm_password, never a role
      // (T-05.1-64). A cleared zone is null: the team default.
      const req = register({
        registerRequest: {
          github_login: normalizeGithubHandle(values.github_login),
          username: values.username.trim(),
          name: values.name.trim(),
          email: values.email.trim(),
          password: values.password,
          telegram_handle: normalizeTelegram(values.telegram_handle) ?? '',
          timezone: values.timezone ?? null,
        },
      })
      // Read the result (access token) once, then drop the request (password) and the result from
      // the mutation cache, success or failure.
      const res = await req.unwrap().finally(() => req.reset())
      startSession(dispatch, res)
      message.success(t('auth.welcomeToast', { name: res.user.name }))
      onRegistered()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'github_account_taken') {
        setGithubTaken(true)
        focusField('github_login')
      } else if (code !== undefined && Object.hasOwn(FIELD_OF_CODE, code)) {
        form.setFields([{ name: FIELD_OF_CODE[code], errors: [errorMessage(code, language)] }])
        focusField(FIELD_OF_CODE[code])
      } else {
        setFormError((prev) => ({ text: errorMessage(code, language), seq: (prev?.seq ?? 0) + 1 }))
      }
    } finally {
      submitting.current = false
    }
  }

  return (
    <Form
      form={form}
      name="register"
      layout="vertical"
      requiredMark={false}
      initialValues={{ timezone: null }}
      onFinish={(values) => void handleFinish(values)}
      onFinishFailed={() => setSubmitted(true)}
      validateTrigger={submitted ? ['onBlur', 'onChange'] : 'onBlur'}
      scrollToFirstError={{ focus: true }}
    >
      {formError && (
        // The Alert keeps role="alert"; the wrapper takes focus so the refusal is read first.
        <div ref={alertRef} tabIndex={-1} style={{ outline: 'none', marginBottom: token.marginMD }}>
          <Alert type="error" title={formError.text} />
        </div>
      )}
      <Form.Item
        label={t('auth.githubLabel')}
        name="github_login"
        extra={t('auth.githubExtra')}
        validateFirst
        validateStatus={githubTaken ? 'error' : undefined}
        help={
          githubTaken ? (
            <>
              {errorMessage('github_account_taken', language)}{' '}
              <Link to={getRouteLogin()}>{t('auth.signIn')}</Link>
            </>
          ) : undefined
        }
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeGithubHandle(value)
              if (!handle) return reject(t('auth.githubRequired'))
              if (!isValidGithubHandle(handle)) return reject(errorMessage('github_login_invalid', language))
              return Promise.resolve()
            },
          },
        ]}
      >
        <Input
          size="large"
          prefix={<GithubOutlined />}
          placeholder="ivan-dev"
          autoFocus
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          onChange={() => setGithubTaken(false)}
        />
      </Form.Item>
      <Form.Item
        label={t('profile.username')}
        name="username"
        extra={t('auth.usernameExtra')}
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const trimmed = (value ?? '').trim()
              if (!trimmed) return reject(t('profile.usernameRequired'))
              if (!USERNAME_RE.test(trimmed)) return reject(errorMessage('username_invalid', language))
              return Promise.resolve()
            },
          },
        ]}
      >
        <Input
          size="large"
          placeholder="ivan"
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
      </Form.Item>
      <Form.Item
        label={t('auth.nameLabel')}
        name="name"
        extra={t('auth.nameExtra')}
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const trimmed = (value ?? '').trim()
              if (!trimmed) return reject(t('auth.nameRequired'))
              if (trimmed.length > NAME_MAX) return reject(t('profile.displayNameMax'))
              return Promise.resolve()
            },
          },
        ]}
      >
        <Input size="large" placeholder="Ivan Petrov" autoComplete="name" />
      </Form.Item>
      <Form.Item
        label={t('profile.email')}
        name="email"
        extra={t('auth.emailExtra')}
        validateFirst
        rules={[
          { required: true, whitespace: true, message: t('auth.emailRequired') },
          { type: 'email', transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
          { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: t('profile.emailInvalid') },
        ]}
      >
        {/* inputMode, not type="email": the native check would block the submit before the
            form's own rules show their line. */}
        <Input
          size="large"
          inputMode="email"
          prefix={<MailOutlined />}
          placeholder="ivan@example.com"
          autoComplete="email"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
      </Form.Item>
      <Form.Item
        label={t('auth.passwordLabel')}
        name="password"
        extra={t('auth.passwordExtra')}
        // The rule reads the username, so a username edit re-checks the password.
        dependencies={['username']}
        validateFirst
        rules={[
          { required: true, message: t('auth.enterPassword') },
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) => {
              const password = value ?? ''
              if (password.length < PASSWORD_MIN) return reject(errorMessage('password_too_short', language))
              const username = String(getFieldValue('username') ?? '').trim()
              if (username && password.toLowerCase() === username.toLowerCase()) {
                return reject(errorMessage('password_matches_username', language))
              }
              return Promise.resolve()
            },
          }),
        ]}
      >
        <Input.Password size="large" autoComplete="new-password" maxLength={PASSWORD_MAX} />
      </Form.Item>
      <Form.Item
        label={t('auth.confirmPasswordLabel')}
        name="confirm_password"
        dependencies={['password']}
        validateFirst
        rules={[
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) =>
              (value ?? '') === (getFieldValue('password') ?? '')
                ? Promise.resolve()
                : reject(t('password.mismatch')),
          }),
        ]}
      >
        <Input.Password size="large" autoComplete="new-password" maxLength={PASSWORD_MAX} />
      </Form.Item>
      <Form.Item
        label={t('profile.telegram')}
        name="telegram_handle"
        extra={t('auth.telegramExtra')}
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeTelegram(value)
              if (handle === null) return reject(t('auth.telegramRequired'))
              if (!isValidTelegram(handle)) return reject(t('profile.telegramInvalid'))
              return Promise.resolve()
            },
          },
        ]}
      >
        <Input
          size="large"
          placeholder="@ivan_petrov"
          autoComplete="off"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
      </Form.Item>
      <Form.Item
        label={t('profile.timeZone')}
        name="timezone"
        extra={
          zonesFailed ? (
            t('timeZone.zoneListFailed')
          ) : (
            <Space orientation="vertical" size={4} style={{ display: 'flex', marginTop: token.marginXXS }}>
              <span>
                {t('auth.zonePurpose', {
                  team: teamTimezone
                    ? t('timeZone.teamTime', { label: teamZoneLabel(teamTimezone) })
                    : t('timeZone.teamTimeDefault'),
                })}
              </span>
              {shownZone && <TimeZoneNowLine zone={shownZone} now={now} />}
            </Space>
          )
        }
      >
        <TimeZoneSelect
          size="large"
          allowClear
          placeholder={
            teamTimezone
              ? t('timeZone.teamDefaultWithOffset', {
                  zone: teamTimezone,
                  offset: zoneOffsetLabel(teamTimezone, now),
                })
              : t('timeZone.teamDefault')
          }
        />
      </Form.Item>
      <Form.Item style={{ marginBottom: token.marginMD }}>
        <Button type="primary" htmlType="submit" size="large" block loading={isLoading}>
          {t('auth.createAccount')}
        </Button>
        {/* A polite live region that exists before the line appears, so it is announced. */}
        <div aria-live="polite">
          {isLoading && (
            <Text
              type="secondary"
              style={{ display: 'block', fontSize: token.fontSizeSM, marginTop: token.marginXS }}
            >
              {t('auth.checkingGithub')}
            </Text>
          )}
        </div>
      </Form.Item>
      <Text type="secondary" style={{ display: 'block', textAlign: 'center' }}>
        {t('auth.haveAccount')} <Link to={getRouteLogin()}>{t('auth.signIn')}</Link>
      </Text>
    </Form>
  )
}
