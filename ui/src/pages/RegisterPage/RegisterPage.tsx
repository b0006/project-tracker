import { Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { RegisterForm } from '@/features/RegisterAccount'
import { useGetAuthOptionsQuery } from '@/entities/User'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'

const { Title, Text } = Typography

/**
 * `/group12`: the team's one fixed registration link (D-27, UI-SPEC "Registration page").
 * Public, outside AuthGuard and the app shell: no token and no invite. `GET /auth/options`
 * gates the form on `registration`; the server still fails closed on submit.
 */
export const RegisterPage = () => {
  const navigate = useNavigate()
  const { data: options } = useGetAuthOptionsQuery()

  return (
    <AuthLayout maxWidth={480}>
      <Title level={3} style={{ marginBottom: 4 }}>
        Join {APP_NAME}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
        Create your account. You'll join the team as a member.
      </Text>
      {options?.registration === true && (
        <RegisterForm onRegistered={() => navigate(getRouteRoot(), { replace: true })} />
      )}
    </AuthLayout>
  )
}
