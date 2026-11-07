import { App, Button, Card, Typography, theme } from 'antd'
import { useSelector } from 'react-redux'
import { useLocation, useNavigate } from 'react-router-dom'
import { ChangePasswordForm } from '@/features/ChangePassword'
import { clear, selectUser, useLogoutMutation } from '@/entities/User'
import { clearAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { getRouteDashboard, getRouteLogin } from '@/shared/const/router'
import { useAppDispatch } from '@/shared/lib/hooks'

const { Title, Text } = Typography

interface LocationState {
  from?: { pathname?: string; search?: string }
}

/**
 * Forced "Set your password" page (ACCT-02, UI-SPEC §4). It sits inside AuthGuard but outside
 * AppShell, so a user with a temporary password can do nothing else. The guard sends every
 * other route here while `must_change_password` is set, so Back cannot escape.
 */
export const ChangePasswordPage = () => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const user = useSelector(selectUser)
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const location = useLocation()
  const [logout] = useLogoutMutation()

  const from = (location.state as LocationState | null)?.from
  const target = from?.pathname ? `${from.pathname}${from.search ?? ''}` : getRouteDashboard()

  const handleSuccess = () => {
    message.success(`Password set. Welcome to ${APP_NAME}!`)
    navigate(target, { replace: true })
  }

  // Same as the Header logout: no banner on Login.
  const handleLogout = async () => {
    try {
      await logout().unwrap()
    } catch {
      // noop
    }
    clearAccessToken()
    dispatch(clear())
    navigate(getRouteLogin(), { replace: true })
  }

  if (!user) return null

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
          Set your password
        </Title>
        <Text type="secondary" style={{ display: 'block', marginBottom: 4 }}>
          You logged in with a temporary password. Set your own password to continue.
        </Text>
        <Text type="secondary" style={{ display: 'block', marginBottom: 24, fontSize: token.fontSizeSM }}>
          Logged in as @{user.username}
        </Text>
        <ChangePasswordForm mode="forced" username={user.username} onSuccess={handleSuccess} />
        <div style={{ textAlign: 'center' }}>
          <Button type="link" onClick={handleLogout}>
            Log out
          </Button>
        </div>
      </Card>
    </div>
  )
}
