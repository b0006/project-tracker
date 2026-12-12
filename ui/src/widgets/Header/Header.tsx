import { Button, Dropdown, Grid, Layout, Space, Switch, Typography, theme } from 'antd'
import {
  LogoutOutlined,
  MenuOutlined,
  MoonOutlined,
  SearchOutlined,
  SettingOutlined,
  SunOutlined,
} from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useNavigate } from 'react-router-dom'
import { RoleTag, isLeadUser, isSubLead, selectUser } from '@/entities/User'
import { useLogout } from '@/features/Logout'
import { LanguageSwitcher } from '@/features/LanguageSwitcher'
import { useThemeContext } from '@/shared/lib/theme'
import { getRouteSettings } from '@/shared/const/router'
import { NotificationBell } from '@/widgets/NotificationBell'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { SIDEBAR_COLLAPSED_WIDTH, SIDEBAR_WIDTH } from '@/shared/const/layout'
import { APP_NAME } from '@/shared/const/app'

const { Header: AntHeader } = Layout
const { Text } = Typography

interface Props {
  collapsed: boolean
  /** Opens Quick open (UI-SPEC U4: a visible trigger for the Cmd/Ctrl+K palette). */
  onOpenSearch?: () => void
  /** Phone width (below `md`, U27): no fixed sidebar, so the header starts at the left edge and
   * shows a menu button that opens the navigation Drawer. */
  isPhone?: boolean
  onOpenNav?: () => void
  /** Whether the phone navigation Drawer is open (for the menu button's aria-expanded). */
  navOpen?: boolean
}

// The hint only; a wrong guess changes the label, not the shortcut (both keys work everywhere).
const IS_MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/i.test(navigator.userAgent)
const SHORTCUT_HINT = IS_MAC ? '⌘K' : 'Ctrl K'
const SEARCH_LABEL = `Search tickets (${IS_MAC ? '⌘K' : 'Ctrl+K'})`

export const Header = ({ collapsed, onOpenSearch, isPhone = false, onOpenNav, navOpen = false }: Props) => {
  const user = useSelector(selectUser)
  const navigate = useNavigate()
  const handleLogout = useLogout()
  const { isDarkMode, toggleTheme, tokens } = useThemeContext()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()

  return (
    <AntHeader
      style={{
        position: 'fixed',
        top: 0,
        left: isPhone ? 0 : collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH,
        right: 0,
        zIndex: 100,
        padding: isPhone ? '0 16px' : '0 24px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        transition: 'left 0.2s',
        background: tokens.colorBgHeader,
        borderBottom: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      <Space size={8}>
        {isPhone && (
          <Button
            type="text"
            icon={<MenuOutlined />}
            aria-label="Open navigation"
            aria-expanded={navOpen}
            onClick={onOpenNav}
          />
        )}
        {/* Below sm the title is hidden; it used to wrap letter by letter there (U27). */}
        {screens.sm !== false && (
          <Text strong style={{ fontSize: 16, whiteSpace: 'nowrap' }}>
            {APP_NAME}
          </Text>
        )}
      </Space>
      <Space size={isPhone ? 8 : 16}>
        {onOpenSearch && (
          <Button
            icon={<SearchOutlined />}
            aria-label={SEARCH_LABEL}
            title={screens.sm ? undefined : SEARCH_LABEL}
            onClick={onOpenSearch}
          >
            {screens.sm && (
              <>
                Search <Text keyboard>{SHORTCUT_HINT}</Text>
              </>
            )}
          </Button>
        )}
        <LanguageSwitcher />
        <Switch
          checked={isDarkMode}
          onChange={toggleTheme}
          checkedChildren={<MoonOutlined />}
          unCheckedChildren={<SunOutlined />}
        />
        {user && (
          <>
            <NotificationBell />
            {/* Click, not hover (the row-actions menu does the same): it works on touch, and the
                trigger is a real button, so keyboard and screen-reader users reach it too. */}
            <Dropdown
              trigger={['click']}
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
                        <RoleTag isLead={isLeadUser(user)} subLead={isSubLead(user)} />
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
              <Button
                type="text"
                aria-label={`Account menu for ${user.name}`}
                style={{ display: 'inline-flex', alignItems: 'center', gap: 8, paddingInline: 4 }}
              >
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
              </Button>
            </Dropdown>
          </>
        )}
      </Space>
    </AntHeader>
  )
}
