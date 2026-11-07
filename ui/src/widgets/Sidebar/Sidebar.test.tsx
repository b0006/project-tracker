import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
import { Sidebar } from './Sidebar'

vi.mock('@/shared/lib/theme', () => ({
  useThemeContext: () => ({ tokens: { colorBgSidebar: 'transparent' } }),
}))

const renderAs = (role: 'lead' | 'member', path = '/') => {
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
        <Sidebar collapsed={false} onToggleCollapse={() => {}} />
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

  it('shows My work (HomeOutlined), Team (TeamOutlined) then Report (FileTextOutlined) at the top', () => {
    renderAs('member')
    const [home, team, report] = screen.getAllByRole('menuitem')
    expect(home).toHaveTextContent('My work')
    expect(home.querySelector('.anticon-home')).not.toBeNull()
    expect(team).toHaveTextContent('Team')
    expect(team.querySelector('.anticon-team')).not.toBeNull()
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

  it('orders the whole menu for a lead (final Phase 3 order)', () => {
    renderAs('lead')
    const labels = screen.getAllByRole('menuitem').map((el) => el.textContent)
    expect(labels).toEqual([
      'My work',
      'Team',
      'Report',
      'Board',
      'Cycles',
      'Active',
      'My Backlog',
      'Backlog',
      'Archive',
      'Users',
      'Settings',
    ])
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
})
