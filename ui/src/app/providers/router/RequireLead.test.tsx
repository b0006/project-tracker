import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { RequireLead } from './RequireLead'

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

const renderAs = (role: 'lead' | 'member', variant: 'users' | 'report' = 'users') => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(
    setUser({
      id: 4,
      username: 'masha',
      name: 'Masha',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[variant === 'users' ? '/users' : '/report/team']}>
        <App>
          <Routes>
            <Route
              path="/users"
              element={
                <RequireLead>
                  <div>Users page</div>
                </RequireLead>
              }
            />
            <Route
              path="/report/team"
              element={
                <RequireLead
                  subTitle="Only a team lead can see the team report. Your own report is under Report."
                  action={{ label: 'Go to my report', to: '/report' }}
                >
                  <div>Team report page</div>
                </RequireLead>
              }
            />
            <Route path="/report" element={<div>My report page</div>} />
            <Route path="/" element={<div>My work page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('RequireLead', () => {
  it('a member opening /users sees "Leads only" in place and can go to My work', () => {
    renderAs('member')
    expect(screen.getByText('Leads only')).toBeInTheDocument()
    expect(screen.queryByText('Users page')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Go to my work' }))
    expect(screen.getByText('My work page')).toBeInTheDocument()
  })

  it('keeps the users copy by default', () => {
    renderAs('member')
    expect(
      screen.getByText(
        "Only a team lead can manage users. Ask your lead if a teammate's account needs changing.",
      ),
    ).toBeInTheDocument()
  })

  it('a member on /report/team gets the report copy and Go to my report', () => {
    renderAs('member', 'report')
    expect(screen.getByText('Leads only')).toBeInTheDocument()
    expect(
      screen.getByText('Only a team lead can see the team report. Your own report is under Report.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Team report page')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Go to my work' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Go to my report' }))
    expect(screen.getByText('My report page')).toBeInTheDocument()
  })

  it('a lead sees the page', () => {
    renderAs('lead')
    expect(screen.getByText('Users page')).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).not.toBeInTheDocument()
  })
})
