import { Alert, Card, Typography, theme, type AlertProps } from 'antd'
import { Navigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { LoginForm } from '@/features/AuthByCredentials'
import {
  selectIsAuthenticated,
  selectIsInitializing,
  selectLogoutReason,
  type LogoutReason,
} from '@/entities/User'
import { getRouteDashboard } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'

const { Title, Text } = Typography

// UI-SPEC "Login page: logout reasons". A manual logout clears the reason, so it shows none.
const LOGOUT_BANNER: Record<LogoutReason, Pick<AlertProps, 'type' | 'title' | 'description'>> = {
  session_revoked: {
    type: 'info',
    title: "You've been logged out.",
    description:
      'Your password was changed or reset. Log in with your current password. If your lead reset it, use the temporary password they sent you.',
  },
  account_deactivated: {
    type: 'warning',
    title: 'Your account is deactivated.',
    description: 'Ask your team lead if you think this is a mistake.',
  },
  expired: {
    type: 'info',
    title: 'Your session expired.',
    description: 'Log in again to continue.',
  },
}

export const LoginPage = () => {
  const { token } = theme.useToken()
  const isAuthenticated = useSelector(selectIsAuthenticated)
  const isInitializing = useSelector(selectIsInitializing)
  const logoutReason = useSelector(selectLogoutReason)

  if (!isInitializing && isAuthenticated) {
    return <Navigate to={getRouteDashboard()} replace />
  }

  const banner = logoutReason ? LOGOUT_BANNER[logoutReason] : null

  return (
    <div
      style={{
        display: 'grid',
        placeItems: 'center',
        minHeight: '100vh',
        background: token.colorBgLayout,
        padding: 24,
      }}
    >
      <Card style={{ width: '100%', maxWidth: 420 }}>
        <Title level={3} style={{ marginBottom: 4 }}>
          {APP_NAME}
        </Title>
        <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
          Sign in to continue
        </Text>
        {banner && <Alert showIcon {...banner} style={{ marginBottom: 16 }} />}
        <LoginForm />
      </Card>
    </div>
  )
}
