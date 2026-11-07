import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { RequireLead } from './RequireLead'

const renderAs = (role: 'lead' | 'member') => {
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
      <MemoryRouter initialEntries={['/users']}>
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
            <Route path="/dashboard" element={<div>Dashboard page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('RequireLead', () => {
  it('a member opening /users sees "Leads only" in place and can go to the dashboard', () => {
    renderAs('member')
    expect(screen.getByText('Leads only')).toBeInTheDocument()
    expect(screen.queryByText('Users page')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Go to dashboard' }))
    expect(screen.getByText('Dashboard page')).toBeInTheDocument()
  })

  it('a lead sees the page', () => {
    renderAs('lead')
    expect(screen.getByText('Users page')).toBeInTheDocument()
    expect(screen.queryByText('Leads only')).not.toBeInTheDocument()
  })
})
