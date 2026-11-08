import { useRef } from 'react'
import { App, Button, Form, Input, Typography, theme } from 'antd'
import { GithubOutlined, MailOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import {
  EMAIL_INVALID,
  EMAIL_MAX,
  isValidTelegram,
  normalizeTelegram,
  startSession,
  TELEGRAM_INVALID,
  useRegisterMutation,
} from '@/entities/User'
import { isValidGithubHandle, normalizeGithubHandle } from '@/entities/GitHub'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getRouteLogin } from '@/shared/const/router'

const { Text } = Typography

interface FormValues {
  github_login: string
  username: string
  name: string
  email: string
  password: string
  confirm_password: string
  telegram_handle: string
}

// The server's rules (registration_service.validate), mirrored for early feedback only.
const USERNAME_RE = /^[A-Za-z0-9._-]{2,32}$/
const NAME_MAX = 200
const PASSWORD_MIN = 10

const GITHUB_EXTRA =
  'Your GitHub account must be a member of the ulbi-project-group-12 organization on GitHub. We check this when you create the account. A leading @ is fine.'

const reject = (text: string) => Promise.reject(new Error(text))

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
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const dispatch = useAppDispatch()
  const [form] = Form.useForm<FormValues>()
  const [register, { isLoading }] = useRegisterMutation()
  const submitting = useRef(false)

  const handleFinish = async (values: FormValues) => {
    if (submitting.current) return
    submitting.current = true
    try {
      // Exactly the six fields the server takes: never confirm_password, never a role (T-05.1-64).
      const req = register({
        registerRequest: {
          github_login: normalizeGithubHandle(values.github_login),
          username: values.username.trim(),
          name: values.name.trim(),
          email: values.email.trim(),
          password: values.password,
          telegram_handle: normalizeTelegram(values.telegram_handle) ?? '',
        },
      })
      // Read the result (access token) once, then drop the request (password) and the result from
      // the mutation cache, success or failure.
      const res = await req.unwrap().finally(() => req.reset())
      startSession(dispatch, res)
      message.success(`Welcome to the team, ${res.user.name}.`)
      onRegistered()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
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
      onFinish={(values) => void handleFinish(values)}
      scrollToFirstError={{ focus: true }}
    >
      <Form.Item
        label="GitHub username"
        name="github_login"
        extra={GITHUB_EXTRA}
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeGithubHandle(value)
              if (!handle) return reject('Enter your GitHub username.')
              if (!isValidGithubHandle(handle)) return reject(errorMessage('github_login_invalid'))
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
        />
      </Form.Item>
      <Form.Item
        label="Username"
        name="username"
        extra="You'll sign in with it. 2–32 letters, numbers, dots, dashes or underscores."
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const trimmed = (value ?? '').trim()
              if (!trimmed) return reject('Enter a username.')
              if (!USERNAME_RE.test(trimmed)) return reject(errorMessage('username_invalid'))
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
        label="Your name"
        name="name"
        extra="How teammates see you in the tracker."
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const trimmed = (value ?? '').trim()
              if (!trimmed) return reject('Enter your name.')
              if (trimmed.length > NAME_MAX) return reject('Use at most 200 characters.')
              return Promise.resolve()
            },
          },
        ]}
      >
        <Input size="large" placeholder="Ivan Petrov" autoComplete="name" />
      </Form.Item>
      <Form.Item
        label="Email"
        name="email"
        extra="We'll send a link to confirm it. You can also sign in with it."
        validateFirst
        rules={[
          { required: true, whitespace: true, message: 'Enter your email address.' },
          { type: 'email', transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
          { max: EMAIL_MAX, transform: (v?: string) => v?.trim(), message: EMAIL_INVALID },
        ]}
      >
        <Input
          size="large"
          type="email"
          prefix={<MailOutlined />}
          placeholder="ivan@example.com"
          autoComplete="email"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
      </Form.Item>
      <Form.Item
        label="Password"
        name="password"
        extra="At least 10 characters. It can't be your username."
        validateFirst
        rules={[
          { required: true, message: 'Enter a password.' },
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) => {
              const password = value ?? ''
              if (password.length < PASSWORD_MIN) return reject(errorMessage('password_too_short'))
              const username = String(getFieldValue('username') ?? '').trim()
              if (username && password.toLowerCase() === username.toLowerCase()) {
                return reject(errorMessage('password_matches_username'))
              }
              return Promise.resolve()
            },
          }),
        ]}
      >
        <Input.Password size="large" autoComplete="new-password" />
      </Form.Item>
      <Form.Item
        label="Confirm password"
        name="confirm_password"
        dependencies={['password']}
        validateFirst
        rules={[
          ({ getFieldValue }) => ({
            validator: (_, value: string | undefined) =>
              (value ?? '') === (getFieldValue('password') ?? '')
                ? Promise.resolve()
                : reject("Passwords don't match."),
          }),
        ]}
      >
        <Input.Password size="large" autoComplete="new-password" />
      </Form.Item>
      <Form.Item
        label="Telegram"
        name="telegram_handle"
        extra="Your Telegram username, from Telegram → Settings. A leading @ is fine."
        validateFirst
        rules={[
          {
            validator: (_, value: string | undefined) => {
              const handle = normalizeTelegram(value)
              if (handle === null) return reject('Enter your Telegram username.')
              if (!isValidTelegram(handle)) return reject(TELEGRAM_INVALID)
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
      <Form.Item style={{ marginBottom: token.marginMD }}>
        <Button type="primary" htmlType="submit" size="large" block loading={isLoading}>
          Create account
        </Button>
        {/* A polite live region that exists before the line appears, so it is announced. */}
        <div aria-live="polite">
          {isLoading && (
            <Text
              type="secondary"
              style={{ display: 'block', fontSize: token.fontSizeSM, marginTop: token.marginXS }}
            >
              Checking your GitHub membership…
            </Text>
          )}
        </div>
      </Form.Item>
      <Text type="secondary" style={{ display: 'block', textAlign: 'center' }}>
        Already have an account? <Link to={getRouteLogin()}>Sign in</Link>
      </Text>
    </Form>
  )
}
