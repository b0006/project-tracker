import { Dropdown, Grid, Layout, Space, Switch, Typography, theme } from 'antd'
import { LogoutOutlined, MoonOutlined, SettingOutlined, SunOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { RoleTag, clear, isLeadUser, selectUser, useLogoutMutation } from '@/entities/User'
import { useAppDispatch } from '@/shared/lib/hooks'
import { useThemeContext } from '@/shared/lib/theme'
import { clearAccessToken } from '@/shared/api'
import { getRouteLogin, getRouteSettings } from '@/shared/const/router'
import { NotificationBell } from '@/widgets/NotificationBell'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { SIDEBAR_COLLAPSED_WIDTH, SIDEBAR_WIDTH } from '@/shared/const/layout'
import { APP_NAME } from '@/shared/const/app'

const { Header: AntHeader } = Layout
const { Text } = Typography

interface Props {
  collapsed: boolean
}

export const Header = ({ collapsed }: Props) => {
  const user = useSelector(selectUser)
  const dispatch = useAppDispatch()
  const navigate = useNavigate()
  const [logout] = useLogoutMutation()
  const { isDarkMode, toggleTheme, tokens } = useThemeContext()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()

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

  return (
    <AntHeader
      style={{
        position: 'fixed',
        top: 0,
        left: collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH,
        right: 0,
        zIndex: 100,
        padding: '0 24px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        transition: 'left 0.2s',
        background: tokens.colorBgHeader,
        borderBottom: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Text strong style={{ fontSize: 16 }}>{APP_NAME}</Text>
      <Space size={16}>
        <Switch
          checked={isDarkMode}
          onChange={toggleTheme}
          checkedChildren={<MoonOutlined />}
          unCheckedChildren={<SunOutlined />}
        />
        {user && (
          <>
            <NotificationBell />
            <Dropdown
              menu={{
                items: [
                  // Non-interactive identity label (UI-SPEC "Header user menu", D13). It wraps.
                  {
                    type: 'group',
                    key: 'me',
                    label: (
                      <Space size={4} wrap style={{ maxWidth: 240, whiteSpace: 'normal' }}>
                        <Text strong>{user.name}</Text>
                        <Text type="secondary">·</Text>
                        <Text type="secondary">@{user.username}</Text>
                        <Text type="secondary">·</Text>
                        <RoleTag isLead={isLeadUser(user)} />
                      </Space>
                    ),
                  },
                  {
                    key: 'settings',
                    icon: <SettingOutlined />,
                    label: 'Settings',
                    onClick: () => navigate(getRouteSettings()),
                  },
                  { key: 'logout', icon: <LogoutOutlined />, label: 'Log out', onClick: handleLogout },
                ],
              }}
            >
              <Space style={{ cursor: 'pointer' }}>
                <UserAvatar name={user.name} color={user.avatar_color} size="small" />
                {/* Below sm only the avatar shows; long names ellipsize at 160px. */}
                {screens.sm && (
                  <span
                    title={user.name}
                    style={{
                      display: 'inline-block',
                      maxWidth: 160,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                      verticalAlign: 'middle',
                      color: token.colorText,
                    }}
                  >
                    {user.name}
                  </span>
                )}
              </Space>
            </Dropdown>
          </>
        )}
      </Space>
    </AntHeader>
  )
}
