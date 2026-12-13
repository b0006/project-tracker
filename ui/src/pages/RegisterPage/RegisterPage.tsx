import { Alert, Button, Result, Skeleton, Typography, theme } from 'antd'
import { useNavigate } from 'react-router-dom'
import { RegisterForm } from '@/features/RegisterAccount'
import { useGetAuthOptionsQuery } from '@/entities/User'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { getRouteLogin, getRouteRoot } from '@/shared/const/router'
import { APP_NAME } from '@/shared/const/app'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

/**
 * `/group12`: the team's one fixed registration link (D-27, UI-SPEC "Registration page").
 * Public, outside AuthGuard and the app shell: no token and no invite. `GET /auth/options`
 * gates the form on `registration` (loading skeleton, unavailable Result, retry Alert); the flag
 * is advisory and the server still fails closed on submit (U15).
 */
export const RegisterPage = () => {
  const { t } = useLanguageContext()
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
          title={t('auth.registrationUnavailableTitle')}
          subTitle={t('auth.registrationUnavailableSub')}
          extra={<Button onClick={() => navigate(getRouteLogin())}>{t('auth.goToSignIn')}</Button>}
        />
      )
    }
    if (isError) {
      return (
        <Alert
          type="error"
          title={t('auth.formLoadFailed')}
          description={
            <>
              <div>{t('auth.checkConnection')}</div>
              <Button style={{ marginTop: token.marginSM }} onClick={() => void refetch()}>
                {t('auth.reloadForm')}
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
        {t('auth.joinTitle', { app: APP_NAME })}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
        {t('auth.joinSubtitle')}
      </Text>
      {body()}
    </AuthLayout>
  )
}
