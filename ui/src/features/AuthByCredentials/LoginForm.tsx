import { useState } from 'react'
import { Alert, Button, Form, Input } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import { setUser, useLoginMutation } from '@/entities/User'
import { setAccessToken } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { getRouteDashboard } from '@/shared/const/router'

interface LocationState {
  from?: { pathname?: string }
}

export const LoginForm = () => {
  const [login, { isLoading }] = useLoginMutation()
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const [error, setError] = useState<string | null>(null)

  const handleFinish = async (values: { username: string; password: string }) => {
    setError(null)
    try {
      const res = await login({ loginRequest: values }).unwrap()
      setAccessToken(res.access_token)
      dispatch(setUser(res.user))
      const from = (location.state as LocationState | null)?.from?.pathname ?? getRouteDashboard()
      navigate(from, { replace: true })
    } catch (e: unknown) {
      const msg =
        (e as { data?: { detail?: string }; status?: number })?.data?.detail ??
        'Invalid username or password'
      setError(msg)
    }
  }

  return (
    <Form layout="vertical" onFinish={handleFinish} autoComplete="on">
      {error && <Alert type="error" message={error} style={{ marginBottom: 16 }} />}
      <Form.Item
        label="Username"
        name="username"
        rules={[
          { required: true, message: 'Username is required' },
          // Anything non-blank works — no email format enforced.
        ]}
      >
        <Input size="large" autoComplete="username" autoFocus />
      </Form.Item>
      <Form.Item
        label="Password"
        name="password"
        rules={[{ required: true, min: 1 }]}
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
