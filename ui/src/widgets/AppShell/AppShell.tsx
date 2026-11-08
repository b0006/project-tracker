import { useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Drawer, Grid, Layout } from 'antd'
import { Header } from '@/widgets/Header'
import { Sidebar } from '@/widgets/Sidebar'
import { QuickOpen, useQuickOpenShortcut } from '@/widgets/QuickOpen'
import { AccountBanners } from '@/widgets/AccountBanners'
import { useThemeContext } from '@/shared/lib/theme'
import { STORAGE_KEYS } from '@/shared/const/storageKeys'
import {
  HEADER_HEIGHT,
  SIDEBAR_COLLAPSED_WIDTH,
  SIDEBAR_WIDTH,
} from '@/shared/const/layout'

const { Content } = Layout

function getStoredCollapsed(): boolean {
  return localStorage.getItem(STORAGE_KEYS.sidebarCollapsed) === 'true'
}

/**
 * The signed-in chrome: sidebar, header, content, Quick open. Below `md` (U27, closes the Phase 1
 * phone-width todo) the fixed Sider is not rendered: the Header gets a menu button that opens the
 * same menu in a left Drawer, which closes on navigation, and the content uses the full width with
 * 16px padding. `screens.md === false` decides, so a desktop never flashes the phone layout while
 * the breakpoints are still unknown. At `md` and above nothing changes, including the stored
 * collapsed state.
 */
export const AppShell = () => {
  const [collapsed, setCollapsed] = useState(getStoredCollapsed)
  const location = useLocation()
  // The Drawer is open only for the location it was opened on, and only while the viewport is a
  // phone: Back, a link outside the menu or rotating to md+ closes it, and it never reopens by
  // itself afterwards (UI2-WR-03). Derived, not synced in an effect.
  // Keyed by the history entry and the URL: entries created outside the router (or the initial
  // entry) share the key "default", so the path keeps them apart.
  const here = `${location.key}|${location.pathname}${location.search}`
  const [navOpenAt, setNavOpenAt] = useState<string | null>(null)
  // Any move away clears it, so Back then Forward to the same entry never reopens it (R2-WR-02).
  const [seenAt, setSeenAt] = useState(here)
  if (seenAt !== here) {
    setSeenAt(here)
    setNavOpenAt(null)
  }
  // Cmd/Ctrl+K toggles Quick open; New ticket is its first row, so Cmd+K, Enter still creates one.
  const { open: quickOpen, setOpen: setQuickOpen, restoreFocus } = useQuickOpenShortcut()
  const { tokens } = useThemeContext()
  const screens = Grid.useBreakpoint()
  const isPhone = screens.md === false
  const [wasPhone, setWasPhone] = useState(isPhone)
  if (wasPhone !== isPhone) {
    setWasPhone(isPhone)
    if (!isPhone) setNavOpenAt(null)
  }
  const navOpen = isPhone && navOpenAt === here

  const onToggleCollapse = () => {
    const next = !collapsed
    setCollapsed(next)
    localStorage.setItem(STORAGE_KEYS.sidebarCollapsed, String(next))
  }

  const closeNav = () => setNavOpenAt(null)
  const contentLeft = isPhone ? 0 : collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {isPhone ? (
        <Drawer
          open={navOpen}
          onClose={closeNav}
          aria-label="Navigation"
          placement="left"
          title={null}
          closable={false}
          styles={{ body: { padding: 0, background: tokens.colorBgSidebar } }}
        >
          <Sidebar variant="drawer" onNavigate={closeNav} onClose={closeNav} />
        </Drawer>
      ) : (
        <Sidebar collapsed={collapsed} onToggleCollapse={onToggleCollapse} />
      )}
      <Header
        collapsed={collapsed}
        isPhone={isPhone}
        navOpen={navOpen}
        onOpenNav={() => setNavOpenAt(here)}
        onOpenSearch={() => setQuickOpen(true)}
      />
      <Content
        style={{
          marginLeft: contentLeft,
          marginTop: HEADER_HEIGHT,
          transition: 'margin-left 0.2s',
          background: tokens.colorBgContent,
          padding: isPhone ? 16 : 24,
          minHeight: `calc(100vh - ${HEADER_HEIGHT}px)`,
          minWidth: 0,
        }}
      >
        {/* The link-session and confirm-email nudges, on every page above its content (U29). */}
        <AccountBanners />
        <Outlet />
      </Content>
      <QuickOpen open={quickOpen} onClose={() => setQuickOpen(false)} afterClose={restoreFocus} />
    </Layout>
  )
}
