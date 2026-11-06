import { useEffect, useState } from 'react'
import { Outlet } from 'react-router-dom'
import { Layout } from 'antd'
import { Header } from '@/widgets/Header'
import { Sidebar } from '@/widgets/Sidebar'
import { CreateTicketModal } from '@/features/CreateTicket'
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

export const AppShell = () => {
  const [collapsed, setCollapsed] = useState(getStoredCollapsed)
  const [createOpen, setCreateOpen] = useState(false)
  const { tokens } = useThemeContext()

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const isCmd = e.metaKey || e.ctrlKey
      if (isCmd && e.key === 'k') {
        e.preventDefault()
        setCreateOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const onToggleCollapse = () => {
    const next = !collapsed
    setCollapsed(next)
    localStorage.setItem(STORAGE_KEYS.sidebarCollapsed, String(next))
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Sidebar collapsed={collapsed} onToggleCollapse={onToggleCollapse} />
      <Header collapsed={collapsed} />
      <Content
        style={{
          marginLeft: collapsed ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH,
          marginTop: HEADER_HEIGHT,
          transition: 'margin-left 0.2s',
          background: tokens.colorBgContent,
          padding: 24,
          minHeight: `calc(100vh - ${HEADER_HEIGHT}px)`,
        }}
      >
        <Outlet />
      </Content>
      <CreateTicketModal open={createOpen} onClose={() => setCreateOpen(false)} />
    </Layout>
  )
}
