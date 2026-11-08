import { Alert, Button, Result, Skeleton, Typography, theme } from 'antd'
import { useNavigate } from 'react-router-dom'
import { RegisterForm } from '@/features/RegisterAccount'
import { useGetAuthOptionsQuery } from '@/entities/User'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { getRouteLogin, getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'

const { Title, Text } = Typography

/**
 * `/group12`: the team's one fixed registration link (D-27, UI-SPEC "Registration page").
 * Public, outside AuthGuard and the app shell: no token and no invite. `GET /auth/options`
 * gates the form on `registration` (loading skeleton, unavailable Result, retry Alert); the flag
 * is advisory and the server still fails closed on submit (U15).
 */
export const RegisterPage = () => {
  const navigate = useNavigate()
  const { token } = theme.useToken()
  const { data: options, isError, refetch } = useGetAuthOptionsQuery()

  const body = () => {
    if (options?.registration === true) {
      return <RegisterForm onRegistered={() => navigate(getRouteRoot(), { replace: true })} />
    }
    if (options?.registration === false) {
      return (
        <Result
          status="warning"
          title="Registration is temporarily unavailable."
          subTitle="Try again later or ask your team lead."
          extra={<Button onClick={() => navigate(getRouteLogin())}>Go to sign in</Button>}
        />
      )
    }
    if (isError) {
      return (
        <Alert
          type="error"
          title="Couldn't load the registration form."
          description={
            <>
              <div>Check your connection and try again.</div>
              <Button style={{ marginTop: token.marginSM }} onClick={() => void refetch()}>
                Reload registration form
              </Button>
            </>
          }
        />
      )
    }
    return <Skeleton active paragraph={{ rows: 4 }} />
  }

  return (
    <AuthLayout maxWidth={480}>
      <Title level={3} style={{ marginBottom: 4 }}>
        Join {APP_NAME}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
        Create your account. You'll join the team as a member.
      </Text>
      {body()}
    </AuthLayout>
  )
}
