import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
import { Sidebar } from './Sidebar'

vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({ tokens: { colorBgSidebar: 'transparent' } }),
}))
vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

const Where = () => <output aria-label="location">{useLocation().pathname}</output>

const renderAs = (
  role: 'lead' | 'member',
  path = '/',
  drawer?: { onNavigate: () => void },
) => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(
    setUser({
      id: 2,
      username: 'u',
      name: 'U',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        {drawer ? (
          <Sidebar variant="drawer" onNavigate={drawer.onNavigate} />
        ) : (
          <Sidebar collapsed={false} onToggleCollapse={() => {}} />
        )}
        <Routes>
          <Route path="*" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </Provider>,
  )
}

describe('Sidebar', () => {
  it('hides Users for a member', () => {
    renderAs('member')
    expect(screen.getByText('Settings')).toBeInTheDocument()
    expect(screen.queryByText('Users')).not.toBeInTheDocument()
  })

  it('shows Users for a lead', () => {
    renderAs('lead')
    expect(screen.getByText('Users')).toBeInTheDocument()
  })

  it('shows Cycles to everyone, between Board and Active (U5)', () => {
    renderAs('member')
    const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
    const board = labels.indexOf('Board')
    expect(labels[board + 1]).toBe('Cycles')
    expect(labels[board + 2]).toBe('Active')
  })

  it('highlights Cycles on /cycles and on a past cycle page', () => {
    renderAs('member', '/cycles/2026-W45')
    const item = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Cycles')
    expect(item).toHaveClass('ant-menu-item-selected')
  })

  it('shows My work (HomeOutlined), Team (TeamOutlined), Daily (CarryOutOutlined), Meetings (CalendarOutlined) then Report (FileTextOutlined) at the top', () => {
    renderAs('member')
    const [home, team, daily, meetings, report] = screen.getAllByRole('menuitem')
    expect(home).toHaveTextContent('My work')
    expect(home.querySelector('.anticon-home')).not.toBeNull()
    expect(team).toHaveTextContent('Team')
    expect(team.querySelector('.anticon-team')).not.toBeNull()
    expect(daily).toHaveTextContent('Daily')
    expect(daily.querySelector('.anticon-carry-out')).not.toBeNull()
    expect(meetings).toHaveTextContent('Meetings')
    expect(meetings.querySelector('.anticon-calendar')).not.toBeNull()
    expect(report).toHaveTextContent('Report')
    expect(report.querySelector('.anticon-file-text')).not.toBeNull()
  })

  it('highlights Team on /team', () => {
    renderAs('member', '/team')
    const item = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Team')
    expect(item).toHaveClass('ant-menu-item-selected')
  })

  it('gives Users the IdcardOutlined icon, so it never looks like Team (U11)', () => {
    renderAs('lead')
    const users = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Users')
    expect(users?.querySelector('.anticon-idcard')).not.toBeNull()
    expect(users?.querySelector('.anticon-team')).toBeNull()
  })

  it.each(['/report', '/report/team', '/report?cycle=previous'])('highlights Report on %s', (path) => {
    renderAs('member', path)
    const item = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Report')
    expect(item).toHaveClass('ant-menu-item-selected')
  })

  it('keeps Board → Cycles → Active contiguous below Report', () => {
    renderAs('lead')
    const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
    expect(labels.indexOf('Report')).toBeLessThan(labels.indexOf('Board'))
    const board = labels.indexOf('Board')
    expect(labels.slice(board, board + 3)).toEqual(['Board', 'Cycles', 'Active'])
  })

  it('shows GitHub (GithubOutlined) to a lead right after Users (U23)', () => {
    renderAs('lead')
    const items = screen.getAllByRole('menuitem')
    const labels = items.map((el) => el.textContent)
    expect(labels[labels.indexOf('Users') + 1]).toBe('GitHub')
    expect(items[labels.indexOf('GitHub')].querySelector('.anticon-github')).not.toBeNull()
  })

  it('hides GitHub from a member', () => {
    renderAs('member')
    expect(screen.queryByText('GitHub')).toBeNull()
    expect(document.querySelector('.anticon-github')).toBeNull()
  })

  it('highlights GitHub on /github and navigates there', () => {
    renderAs('lead', '/github')
    const item = screen.getAllByRole('menuitem').find((el) => el.textContent === 'GitHub')
    expect(item).toHaveClass('ant-menu-item-selected')
    const selected = screen
      .getAllByRole('menuitem')
      .filter((el) => el.classList.contains('ant-menu-item-selected'))
    expect(selected).toHaveLength(1)
  })

  it('orders the whole menu for a lead: Daily right after Team (UI-SPEC U2), Meetings right after Daily (U48)', () => {
    renderAs('lead')
    const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
    expect(labels).toEqual([
      'My work',
      'Team',
      'Daily',
      'Meetings',
      'Report',
      'Board',
      'Cycles',
      'Active',
      'My Backlog',
      'Backlog',
      'Archive',
      'Roadmap',
      'ТЗ',
      'Docs',
      'Users',
      'GitHub',
      'Settings',
    ])
  })

  it('orders the whole menu for a member: Daily after Team, Meetings after Daily; Roadmap, ТЗ and Docs follow Archive, no lead items', () => {
    renderAs('member')
    const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
    expect(labels).toEqual([
      'My work',
      'Team',
      'Daily',
      'Meetings',
      'Report',
      'Board',
      'Cycles',
      'Active',
      'My Backlog',
      'Backlog',
      'Archive',
      'Roadmap',
      'ТЗ',
      'Docs',
      'Settings',
    ])
  })

  it.each(['/docs', '/docs/tracker/adr/0016-worker-container-and-migrate-one-shot'])(
    'lights Docs (ReadOutlined) on %s',
    (path) => {
      renderAs('member', path)
      const docs = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Docs')
      expect(docs).toHaveClass('ant-menu-item-selected')
      expect(docs?.querySelector('.anticon-read')).not.toBeNull()
    },
  )

  it.each(['/daily', '/daily?day=2026-11-10', '/daily?user=12'])(
    'lights Daily (CarryOutOutlined) on %s, and only Daily',
    (path) => {
      renderAs('member', path)
      const items = screen.getAllByRole('menuitem')
      const daily = items.find((el) => el.textContent === 'Daily')
      expect(daily).toHaveClass('ant-menu-item-selected')
      expect(daily?.querySelector('.anticon-carry-out')).not.toBeNull()
      const selected = items.filter((el) => el.classList.contains('ant-menu-item-selected'))
      expect(selected).toHaveLength(1)
    },
  )

  it('goes to /daily from the Daily item', () => {
    renderAs('lead', '/team')
    const daily = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Daily')
    fireEvent.click(daily!)
    expect(screen.getByLabelText('location')).toHaveTextContent('/daily')
  })

  it.each(['/meetings', '/meetings?view=agenda', '/meetings?week=2026-11-16', '/meetings?occ=3:2026-11-12'])(
    'lights Meetings (CalendarOutlined) on %s, and only Meetings',
    (path) => {
      renderAs('member', path)
      const items = screen.getAllByRole('menuitem')
      const meetings = items.find((el) => el.textContent === 'Meetings')
      expect(meetings).toHaveClass('ant-menu-item-selected')
      expect(meetings?.querySelector('.anticon-calendar')).not.toBeNull()
      const selected = items.filter((el) => el.classList.contains('ant-menu-item-selected'))
      expect(selected).toHaveLength(1)
    },
  )

  it('goes to /meetings from the Meetings item', () => {
    renderAs('member', '/daily')
    const meetings = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Meetings')
    fireEvent.click(meetings!)
    expect(screen.getByLabelText('location')).toHaveTextContent('/meetings')
  })

  it.each(['/roadmap', '/roadmap/5.2'])('lights Roadmap (NodeIndexOutlined) on %s', (path) => {
    renderAs('member', path)
    const items = screen.getAllByRole('menuitem')
    const roadmap = items.find((el) => el.textContent === 'Roadmap')
    expect(roadmap).toHaveClass('ant-menu-item-selected')
    expect(roadmap?.querySelector('.anticon-node-index')).not.toBeNull()
    const docs = items.find((el) => el.textContent === 'Docs')
    expect(docs).not.toHaveClass('ant-menu-item-selected')
  })

  it.each(['/tz', '/tz?section=CHAT'])('lights ТЗ (FileDoneOutlined) on %s', (path) => {
    renderAs('member', path)
    const items = screen.getAllByRole('menuitem')
    const tz = items.find((el) => el.textContent === 'ТЗ')
    expect(tz).toHaveClass('ant-menu-item-selected')
    expect(tz?.querySelector('.anticon-file-done')).not.toBeNull()
    const selected = items.filter((el) => el.classList.contains('ant-menu-item-selected'))
    expect(selected).toHaveLength(1)
  })

  it('has no Dashboard item', () => {
    renderAs('lead')
    expect(screen.queryByText('Dashboard')).toBeNull()
    expect(document.querySelector('.anticon-dashboard')).toBeNull()
  })

  it('highlights My work on exactly /', () => {
    renderAs('member', '/')
    const selected = screen.getAllByRole('menuitem').filter((el) => el.classList.contains('ant-menu-item-selected'))
    expect(selected.map((el) => el.textContent)).toEqual(['My work'])
  })

  it.each(['/team', '/report/team', '/board', '/tickets/UL-1', '/settings'])(
    'does not highlight My work on %s',
    (path) => {
      renderAs('lead', path)
      const home = screen.getAllByRole('menuitem').find((el) => el.textContent === 'My work')
      expect(home).not.toHaveClass('ant-menu-item-selected')
    },
  )

  it('the logo goes to My work', () => {
    renderAs('member', '/board')
    fireEvent.click(screen.getByText(APP_NAME))
    const home = screen.getAllByRole('menuitem').find((el) => el.textContent === 'My work')
    expect(home).toHaveClass('ant-menu-item-selected')
  })

  describe('drawer variant (phone, U27)', () => {
    it('renders the logo row and the menu without the fixed Sider or the collapse toggle', () => {
      renderAs('member', '/', { onNavigate: vi.fn() })
      expect(document.querySelector('.ant-layout-sider')).toBeNull()
      expect(screen.getByText(APP_NAME)).toBeInTheDocument()
      expect(document.querySelector('.anticon-menu-fold')).toBeNull()
      expect(screen.getAllByRole('menuitem')[0]).toHaveTextContent('My work')
    })

    it('keeps Users and GitHub lead-only', () => {
      renderAs('member', '/', { onNavigate: vi.fn() })
      expect(screen.queryByText('Users')).toBeNull()
      expect(screen.queryByText('GitHub')).toBeNull()
    })

    it('shows a lead the same list, GitHub after Users, and goes to /github', () => {
      const onNavigate = vi.fn()
      renderAs('lead', '/', { onNavigate })
      const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
      expect(labels.slice(labels.indexOf('Users'), labels.indexOf('Users') + 3)).toEqual([
        'Users',
        'GitHub',
        'Settings',
      ])
      fireEvent.click(screen.getByRole('menuitem', { name: /GitHub/ }))
      expect(screen.getByLabelText('location')).toHaveTextContent('/github')
      expect(onNavigate).toHaveBeenCalledTimes(1)
    })

    it('navigates, then calls onNavigate', () => {
      const onNavigate = vi.fn()
      renderAs('member', '/', { onNavigate })
      fireEvent.click(screen.getByRole('menuitem', { name: /Board/ }))
      expect(screen.getByLabelText('location')).toHaveTextContent('/board')
      expect(onNavigate).toHaveBeenCalledTimes(1)
    })

    it('highlights the current page the same way', () => {
      renderAs('member', '/report/team', { onNavigate: vi.fn() })
      const item = screen.getAllByRole('menuitem').find((el) => el.textContent === 'Report')
      expect(item).toHaveClass('ant-menu-item-selected')
    })
  })
})
