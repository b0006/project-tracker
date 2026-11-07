import { useState } from 'react'
import { Alert, Button, Form, Input, type AlertProps } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import { setUser, useLoginMutation } from '@/entities/User'
import { errorMessage, getErrorCode, setAccessToken } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getRouteDashboard } from '@/shared/const/router'

interface LocationState {
  from?: { pathname?: string; search?: string }
}

type LoginError = Pick<AlertProps, 'type' | 'title' | 'description'>

// UI-SPEC "Login page: logout reasons and errors". The server only says the account is
// deactivated after a correct password (D19), so that case is a warning, not a credentials error.
const toLoginError = (e: unknown): LoginError => {
  const code = getErrorCode(e)
  if (code === 'account_deactivated') {
    return {
      type: 'warning',
      title: 'Your account is deactivated.',
      description: 'Ask your team lead if you think this is a mistake.',
    }
  }
  return { type: 'error', title: errorMessage(code) }
}

export const LoginForm = () => {
  const [login, { isLoading }] = useLoginMutation()
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState<LoginError | null>(null)

  const handleFinish = async (values: { username: string; password: string }) => {
    setError(null)
    try {
      // Trim only: no charset or case rule on Login, so legacy usernames keep working and the
      // server matches case-insensitively (SEC-06).
      const req = login({
        loginRequest: { username: values.username.trim(), password: values.password },
      })
      // Drop the request (password) and the result (access token) from the mutation cache once
      // read, success or failure: the token lives in memory only (tokenManager).
      const res = await req.unwrap().finally(() => req.reset())
      setAccessToken(res.access_token)
      dispatch(setUser(res.user))
      const from = (location.state as LocationState | null)?.from
      navigate(from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteDashboard(), {
        replace: true,
      })
    } catch (e: unknown) {
      setError(toLoginError(e))
    }
  }

  return (
    <Form layout="vertical" onFinish={handleFinish} autoComplete="on">
      {error && <Alert {...error} showIcon={error.type === 'warning'} style={{ marginBottom: 16 }} />}
      <Form.Item
        label="Username"
        name="username"
        rules={[{ required: true, whitespace: true, message: 'Username is required' }]}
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
      <Form.Item
        label="Password"
        name="password"
        rules={[{ required: true, message: 'Password is required' }]}
      >
        <Input.Password size="large" autoComplete="current-password" />
      </Form.Item>
      <Form.Item>
        <Button type="primary" htmlType="submit" size="large" block loading={isLoading}>
          Log in
        </Button>
      </Form.Item>
    </Form>
  )
}
