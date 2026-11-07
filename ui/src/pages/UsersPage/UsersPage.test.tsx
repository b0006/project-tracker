import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { UsersPage } from './UsersPage'

const createUser = vi.fn()
const forgetCreateResult = vi.fn()
const refetch = vi.fn()
let listState: { data?: User[]; isFetching: boolean; isError: boolean }

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  useListUsersQuery: () => ({ ...listState, refetch }),
  useCreateUserMutation: () => [createUser, { isLoading: false }],
  useResetPasswordMutation: () => [vi.fn()],
  useDeactivateUserMutation: () => [vi.fn()],
  useReactivateUserMutation: () => [vi.fn()],
  useSetUserRoleMutation: () => [vi.fn()],
  useLazyMeQuery: () => [vi.fn()],
}))

// AntD's Table measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const user = (over: Partial<User> = {}): User =>
  ({
    id: 1,
    username: 'lena',
    name: 'Lena Lead',
    role: 'lead',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    ...over,
  }) as User

const me = user()

const renderPage = () => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(setUser(me))
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <UsersPage />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const openCreate = () => {
  fireEvent.click(screen.getByRole('button', { name: /Create account/ }))
  return screen.getByRole('dialog')
}

const fillAndSubmit = (dialog: HTMLElement, username: string, name: string) => {
  fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: username } })
  fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: name } })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))
}

describe('UsersPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    listState = { data: [me], isFetching: false, isError: false }
  })

  it('shows the onboarding hint when the lead is the only active user', () => {
    renderPage()
    expect(screen.getByText("You're the only one here")).toBeInTheDocument()
    expect(screen.getByText('(you)')).toBeInTheDocument()
  })

  it('lists active users first and hides the hint once a teammate exists', () => {
    listState.data = [
      user({ id: 3, name: 'Anna Gone', username: 'anna', role: 'member', is_active: false }),
      user({ id: 2, name: 'Boris', username: 'boris', role: 'member', must_change_password: true }),
      me,
    ]
    renderPage()
    expect(screen.queryByText("You're the only one here")).not.toBeInTheDocument()
    const rows = screen.getAllByRole('row').slice(1)
    expect(rows.map((r) => within(r).getAllByText(/Boris|Lena Lead|Anna Gone/)[0].textContent)).toEqual([
      'Boris',
      'Lena Lead',
      'Anna Gone',
    ])
    expect(within(rows[0]).getByText('temp password')).toBeInTheDocument()
    expect(within(rows[1]).queryByText('temp password')).not.toBeInTheDocument()
    expect(within(rows[2]).getByText('deactivated')).toBeInTheDocument()
    expect(within(rows[1]).getByText('lead').closest('.ant-tag')).toHaveClass('ant-tag-purple')
  })

  it('a failed list shows the error Alert with Retry instead of the table', () => {
    listState = { data: undefined, isFetching: false, isError: true }
    renderPage()
    expect(screen.getByText("Couldn't load users.")).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(refetch).toHaveBeenCalledTimes(1)
  })

  it('a failed refetch keeps the table (and any open reveal in it), with a Retry hint (WR-UI-03)', () => {
    listState = { data: [me], isFetching: false, isError: true }
    renderPage()
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load users.")).not.toBeInTheDocument()
    expect(screen.getByText("Couldn't refresh users.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(refetch).toHaveBeenCalledTimes(1)
  })

  it('a lead creates an account and sees the temporary password once, with no way to close but the button', async () => {
    createUser.mockReturnValue({
      reset: forgetCreateResult,
      unwrap: () =>
        Promise.resolve({
          user: user({ id: 9, username: 'andrey', name: 'Andrey Petrov', role: 'member' }),
          temporary_password: 'K7pQ2mXz9RtV4wNa',
        }),
    })
    renderPage()
    const dialog = openCreate()
    expect(within(dialog).getByText('Create account', { selector: '.ant-modal-title' })).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Member')).toBeChecked()
    fillAndSubmit(dialog, '  andrey ', 'Andrey Petrov')

    expect(await screen.findByText('Account created for Andrey Petrov')).toBeInTheDocument()
    expect(createUser).toHaveBeenCalledWith({
      userCreateRequest: { username: 'andrey', name: 'Andrey Petrov', role: 'member' },
    })
    // The result is read once and dropped from the mutation cache, through the request handle
    // (UserForm.test.tsx checks the real store).
    expect(forgetCreateResult).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent('K7pQ2mXz9RtV4wNa')
    expect(screen.getByRole('button', { name: "I've saved the password" })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Close' })).not.toBeInTheDocument()
    expect(document.querySelector('.ant-modal-close')).toBeNull()
  })

  it('shows username_taken under the Username field and keeps the form open', async () => {
    createUser.mockReturnValue({
      reset: forgetCreateResult,
      unwrap: () => Promise.reject({ status: 409, data: { detail: 'raw', code: 'username_taken' } }),
    })
    renderPage()
    const dialog = openCreate()
    fillAndSubmit(dialog, 'Andrey', 'Andrey Petrov')
    expect(
      await within(dialog).findByText(
        'Username already taken, regardless of letter case. Choose a different one.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Display name')).toHaveValue('Andrey Petrov')
  })

  it('validates the username rule and required display name before calling the server', async () => {
    renderPage()
    const dialog = openCreate()
    fillAndSubmit(dialog, 'a b', '')
    expect(
      await within(dialog).findByText('Use 2–32 letters, numbers, dots, dashes or underscores.'),
    ).toBeInTheDocument()
    expect(await within(dialog).findByText('Enter a display name.')).toBeInTheDocument()
    await waitFor(() => expect(createUser).not.toHaveBeenCalled())
  })

  it('any other create error shows the mapped toast', async () => {
    createUser.mockReturnValue({
      reset: forgetCreateResult,
      unwrap: () => Promise.reject({ status: 403, data: { detail: 'raw', code: 'forbidden' } }),
    })
    renderPage()
    fillAndSubmit(openCreate(), 'andrey', 'Andrey')
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
  })
})
