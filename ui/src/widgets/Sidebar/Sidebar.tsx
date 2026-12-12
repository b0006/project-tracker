import { useState } from 'react'
import { Button, Layout, Menu, theme } from 'antd'
import {
  HomeOutlined,
  AppstoreOutlined,
  UnorderedListOutlined,
  InboxOutlined,
  ContainerOutlined,
  TeamOutlined,
  SettingOutlined,
  ThunderboltOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  ScheduleOutlined,
  FileTextOutlined,
  IdcardOutlined,
  CloseOutlined,
  GithubOutlined,
  ReadOutlined,
  NodeIndexOutlined,
  CarryOutOutlined,
  FileDoneOutlined,
  CalendarOutlined,
} from '@ant-design/icons'
import { useLocation, useNavigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { selectIsLead } from '@/entities/User'
import { useThemeContext } from '@/shared/lib/theme'
import { useLanguageContext } from '@/shared/lib/language'
import { APP_NAME } from '@/shared/const/app'
import {
  getRouteActive,
  getRouteArchive,
  getRouteBacklog,
  getRouteBoard,
  getRouteCycles,
  getRouteDaily,
  getRouteDocs,
  getRouteGitHub,
  getRouteMeetings,
  getRouteMyBacklog,
  getRouteReport,
  getRouteRoadmap,
  getRouteRoot,
  getRouteSettings,
  getRouteTeam,
  getRouteTz,
  getRouteUsers,
} from '@/shared/const/router'
import {
  HEADER_HEIGHT,
  SIDEBAR_WIDTH,
  SIDEBAR_COLLAPSED_WIDTH,
} from '@/shared/const/layout'
import './Sidebar.css'

const { Sider } = Layout

interface Props {
  /** `sider` (default): the fixed, collapsible desktop sidebar. `drawer`: the same logo row and
   * menu for the phone Drawer (U27), without the fixed Sider and without the collapse toggle. */
  variant?: 'sider' | 'drawer'
  collapsed?: boolean
  onToggleCollapse?: () => void
  /** Called after a navigation from the menu or the logo (the phone Drawer closes on it). */
  onNavigate?: () => void
  /** Drawer only: the close button in the logo row (the Drawer covers a 320px screen whole). */
  onClose?: () => void
}

export const Sidebar = ({
  variant = 'sider',
  collapsed = false,
  onToggleCollapse = () => {},
  onNavigate,
  onClose,
}: Props) => {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { token } = theme.useToken()
  const { tokens } = useThemeContext()
  const { t } = useLanguageContext()
  const [logoHovered, setLogoHovered] = useState(false)
  // Members get no Users or GitHub item at all, not a disabled one (UI-SPEC §1). The sidebar renders
  // only after the session boot has set the user, so the item never flashes for a member.
  const isLead = useSelector(selectIsLead)

  // My work (Home), Team and Report sit at the top (D-24, UI-SPEC "Sidebar and routes"); the old
  // Dashboard item is gone and /dashboard redirects to /. Team owns TeamOutlined, so Users moved to
  // IdcardOutlined: two equal icons in the collapsed sidebar would be ambiguous (U11).
  const items = [
    { key: getRouteRoot(),      icon: <HomeOutlined />,         label: t('nav.myWork') },
    { key: getRouteTeam(),      icon: <TeamOutlined />,         label: t('nav.team') },
    // Everyone (D-13, UI-SPEC U2): the async daily, right after Team; the prefix match lights it
    // on /daily?day=… and /daily?user=… (the pathname carries no query).
    { key: getRouteDaily(),     icon: <CarryOutOutlined />,     label: t('nav.daily') },
    // Everyone (D-17, Phase 7 UI-SPEC U48): the team's meetings, right after Daily; the prefix
    // match lights it on /meetings with any query.
    { key: getRouteMeetings(),  icon: <CalendarOutlined />,     label: t('nav.meetings') },
    { key: getRouteReport(),    icon: <FileTextOutlined />,     label: t('nav.report') },
    { key: getRouteBoard(),     icon: <AppstoreOutlined />,     label: t('nav.board') },
    { key: getRouteCycles(),    icon: <ScheduleOutlined />,     label: t('nav.cycles') },
    { key: getRouteActive(),    icon: <ThunderboltOutlined />,  label: t('nav.active') },
    { key: getRouteMyBacklog(), icon: <InboxOutlined />,        label: t('nav.myBacklog') },
    { key: getRouteBacklog(),   icon: <UnorderedListOutlined />, label: t('nav.backlog') },
    { key: getRouteArchive(),   icon: <ContainerOutlined />,    label: t('nav.archive') },
    // Everyone (D-11, UI-SPEC U2): the roadmap, plan before reference, so right before Docs; the
    // prefix match lights it on /roadmap/….
    { key: getRouteRoadmap(),   icon: <NodeIndexOutlined />,    label: t('nav.roadmap') },
    // Everyone (D-13, UI-SPEC U2): the ТЗ coverage, right after Roadmap; the prefix match lights
    // it on /tz with any query (the query is not part of the pathname).
    { key: getRouteTz(),        icon: <FileDoneOutlined />,     label: t('nav.tz') },
    // Everyone (D-16, UI-SPEC U32): the Docs space; the prefix match lights it on /docs/….
    { key: getRouteDocs(),      icon: <ReadOutlined />,         label: t('nav.docs') },
    // Lead-only, like Users, and right after it (UI-SPEC U23): the GitHub status page.
    ...(isLead
      ? [
          { key: getRouteUsers(),  icon: <IdcardOutlined />, label: t('nav.users') },
          { key: getRouteGitHub(), icon: <GithubOutlined />, label: t('nav.github') },
        ]
      : []),
    { key: getRouteSettings(),  icon: <SettingOutlined />,      label: t('nav.settings') },
  ]

  // My work only on exactly `/` (every path starts with `/`); a prefix match for the rest keeps
  // the item lit on sub-routes, e.g. /cycles/2026-W45 → Cycles and /report/team → Report.
  const root = getRouteRoot()
  const selectedKey =
    pathname === root
      ? root
      : (items.map((i) => i.key).find((k) => k !== root && pathname.startsWith(k)) ?? '')

  const go = (to: string) => {
    navigate(to)
    onNavigate?.()
  }

  const menu = (
    <Menu
      mode="inline"
      className="sidebar-menu"
      selectedKeys={[selectedKey]}
      items={items}
      onClick={({ key }) => go(key as string)}
      style={{
        borderRight: 'none',
        background: tokens.colorBgSidebar,
      }}
    />
  )

  if (variant === 'drawer') {
    // One item list and one selectedKey for both variants, so members never get Users here either.
    return (
      <nav aria-label={t('nav.label')}>
        <div
          style={{
            height: HEADER_HEIGHT,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0 16px',
            borderBottom: `1px solid ${token.colorBorderSecondary}`,
          }}
        >
          <span
            role="link"
            tabIndex={0}
            style={{ fontSize: 18, fontWeight: 'bold', color: token.colorPrimary, cursor: 'pointer' }}
            onClick={() => go(getRouteRoot())}
            onKeyDown={(e) => {
              if (e.key === 'Enter') go(getRouteRoot())
            }}
          >
            {APP_NAME}
          </span>
          {onClose && (
            <Button type="text" icon={<CloseOutlined />} aria-label={t('nav.close')} onClick={onClose} />
          )}
        </div>
        {menu}
      </nav>
    )
  }

  return (
    <Sider
      collapsible
      collapsed={collapsed}
      trigger={null}
      width={SIDEBAR_WIDTH}
      collapsedWidth={SIDEBAR_COLLAPSED_WIDTH}
      style={{
        overflow: 'auto',
        height: '100vh',
        position: 'fixed',
        left: 0,
        top: 0,
        bottom: 0,
        zIndex: 101,
        background: tokens.colorBgSidebar,
        borderRight: `1px solid ${token.colorBorderSecondary}`,
      }}
    >
      {/* Logo + collapse toggle — click logo to go home when expanded; when
          collapsed, hovering turns the logo into an unfold trigger. */}
      <div
        style={{
          height: HEADER_HEIGHT,
          display: 'flex',
          alignItems: 'center',
          justifyContent: collapsed ? 'center' : 'space-between',
          padding: collapsed ? 0 : '0 16px',
          cursor: 'pointer',
          borderBottom: `1px solid ${token.colorBorderSecondary}`,
        }}
        onMouseEnter={() => setLogoHovered(true)}
        onMouseLeave={() => setLogoHovered(false)}
        onClick={collapsed && logoHovered ? onToggleCollapse : () => navigate(getRouteRoot())}
      >
        {collapsed ? (
          logoHovered ? (
            <MenuUnfoldOutlined style={{ fontSize: 16, color: token.colorPrimary }} />
          ) : (
            <span style={{ fontSize: 18, fontWeight: 'bold', color: token.colorPrimary }}>
              ST
            </span>
          )
        ) : (
          <>
            <span
              style={{
                fontSize: 18,
                fontWeight: 'bold',
                color: token.colorPrimary,
                whiteSpace: 'nowrap',
              }}
              onClick={(e) => { e.stopPropagation(); navigate(getRouteRoot()) }}
            >
              {APP_NAME}
            </span>
            <MenuFoldOutlined
              style={{ fontSize: 16, color: token.colorTextSecondary, cursor: 'pointer' }}
              onClick={(e) => { e.stopPropagation(); setLogoHovered(false); onToggleCollapse() }}
            />
          </>
        )}
      </div>

      {menu}
    </Sider>
  )
}
