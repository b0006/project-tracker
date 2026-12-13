import { App, Button, Typography, theme } from 'antd'
import { useSelector } from 'react-redux'
import { useLocation, useNavigate } from 'react-router-dom'
import { ChangePasswordForm } from '@/features/ChangePassword'
import { useLogout } from '@/features/Logout'
import { selectUser } from '@/entities/User'
import { useLinkSession } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteRoot } from '@/shared/const/router'
import { AuthLayout } from '@/shared/ui/AuthLayout'
import { useLanguageContext } from '@/shared/lib/language'

const { Title, Text } = Typography

interface LocationState {
  from?: { pathname?: string; search?: string }
}

/**
 * Forced "Set your password" page (ACCT-02, UI-SPEC §4). It sits inside AuthGuard but outside
 * AppShell, so a user with a temporary password can do nothing else. The guard sends every
 * other route here while `must_change_password` is set, so Back cannot escape.
 *
 * After a sign-in by email link this is the person's "Settings → Password" (U9): inside the
 * fresh-link window the temporary password is not asked for (D-10, D-11).
 */
export const ChangePasswordPage = () => {
  const { t } = useLanguageContext()
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const user = useSelector(selectUser)
  const navigate = useNavigate()
  const location = useLocation()
  // Same as the Header logout: no banner on Login.
  const handleLogout = useLogout()
  const link = useLinkSession()

  const from = (location.state as LocationState | null)?.from
  const target = from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteRoot()

  const handleSuccess = () => {
    message.success(t('auth.passwordSetToast', { app: APP_NAME }))
    navigate(target, { replace: true })
  }

  if (!user) return null

  return (
    <AuthLayout>
      <Title level={3} style={{ marginBottom: 4 }}>
        {t('auth.setPasswordTitle')}
      </Title>
      <Text type="secondary" style={{ display: 'block', marginBottom: 4 }}>
        {link ? t('auth.changeLinkSubtitle') : t('auth.changeTempSubtitle')}
      </Text>
      <Text type="secondary" style={{ display: 'block', marginBottom: 24, fontSize: token.fontSizeSM }}>
        {t('auth.loggedInAs', { username: user.username })}
      </Text>
      <ChangePasswordForm
        mode="forced"
        username={user.username}
        currentOptional={link != null}
        onSuccess={handleSuccess}
      />
      <div style={{ textAlign: 'center' }}>
        <Button type="link" onClick={handleLogout}>
          {t('header.logOut')}
        </Button>
      </div>
    </AuthLayout>
  )
}
