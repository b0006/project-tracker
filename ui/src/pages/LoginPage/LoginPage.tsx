import { Card, Typography } from 'antd'
import { Navigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { LoginForm } from '@/features/AuthByCredentials'
import { selectIsAuthenticated, selectIsInitializing } from '@/entities/User'
import { getRouteDashboard } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'

const { Title, Text } = Typography

export const LoginPage = () => {
  const isAuthenticated = useSelector(selectIsAuthenticated)
  const isInitializing = useSelector(selectIsInitializing)

  if (!isInitializing && isAuthenticated) {
    return <Navigate to={getRouteDashboard()} replace />
  }

  return (
    <div
      style={{
        display: 'grid',
        placeItems: 'center',
        minHeight: '100vh',
        background: '#f5f5f5',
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
        <LoginForm />
      </Card>
    </div>
  )
}
