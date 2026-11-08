import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { UsersPage } from './UsersPage'

const createUser = vi.fn()
const forgetCreateResult = vi.fn()
const refetch = vi.fn()
let listState: { data?: User[]; isFetching: boolean; isError: boolean }
let unmappedRows: unknown[] = []

vi.mock('@/entities/User', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/User')>()),
  useListUsersQuery: () => ({ ...listState, refetch }),
  useCreateUserMutation: () => [createUser, { isLoading: false }],
  useResetPasswordMutation: () => [vi.fn()],
  useDeactivateUserMutation: () => [vi.fn()],
  useReactivateUserMutation: () => [vi.fn()],
  useSetUserRoleMutation: () => [vi.fn()],
  useLazyMeQuery: () => [vi.fn()],
  usePatchUserMutation: () => [vi.fn(), { isLoading: false }],
  useCreateLoginLinkMutation: () => [vi.fn()],
}))

vi.mock('@/entities/GitHub', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/entities/GitHub')>()),
  useGetGithubStatusQuery: () => ({ data: undefined, isLoading: true }),
  useListUnmappedAccountsQuery: () => ({ data: unmappedRows }),
  useMapUnmappedAccountMutation: () => [vi.fn(), { isLoading: false }],
  useDismissUnmappedAccountMutation: () => [vi.fn(), { isLoading: false }],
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
    unmappedRows = []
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

  // UI audit fix 3: the page's block gaps are the md step of the scale (16 px, AntD `margin`),
  // never a hand-written 16 nor `marginMD` (20 px, off the declared scale).
  it('spaces the header, the Alerts and the unmapped card with the 16 px md token', () => {
    listState = { data: [me], isFetching: false, isError: true }
    unmappedRows = [
      {
        id: 7,
        login: 'ivan-dev',
        last_seen: new Date().toISOString(),
        sample_ref: 'feat/UL-42-login',
        suggestions: [],
      },
    ]
    renderPage()
    const blocks = [
      screen.getByRole('heading', { level: 3, name: 'Users' }).parentElement,
      screen.getByText("Couldn't refresh users.").closest('.ant-alert'),
      screen.getByText('Unmapped GitHub accounts').closest('.ant-card'),
      screen.getByText("You're the only one here").closest('.ant-alert'),
    ]
    for (const block of blocks) expect(block).toHaveStyle({ marginBottom: '16px' })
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

  describe('GitHub column (U18, U19)', () => {
    const NOT_SEEN_TIP =
      "GitHub hasn't sent any activity from this handle yet. The account is matched by GitHub's numeric id the first time it shows up, so check the spelling if this stays."

    const rowFor = (name: string) =>
      screen.getAllByRole('row').find((r) => within(r).queryByText(name)) as HTMLElement

    it('the GitHub column comes after Username, Email and Telegram', () => {
      renderPage()
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      expect(headers.indexOf('GitHub')).toBe(headers.indexOf('Username') + 3)
    })

    it('a bound handle is an external @login link with no note', () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member', github_login: 'boris-gh', github_linked: true })]
      renderPage()
      const link = within(rowFor('Boris')).getByRole('link', { name: '@boris-gh' })
      expect(link).toHaveAttribute('href', 'https://github.com/boris-gh')
      expect(link).toHaveAttribute('target', '_blank')
      expect(link).toHaveAttribute('rel', expect.stringContaining('noopener'))
      expect(within(rowFor('Boris')).queryByText(/not seen yet/)).not.toBeInTheDocument()
    })

    it('a handle GitHub has not sent yet carries the not seen yet note with its tooltip', async () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member', github_login: 'boris-gh', github_linked: false })]
      renderPage()
      const row = rowFor('Boris')
      expect(within(row).getByRole('link', { name: '@boris-gh' })).toBeInTheDocument()
      const note = within(row).getByText('· not seen yet')
      fireEvent.mouseEnter(note)
      expect(await screen.findByText(NOT_SEEN_TIP)).toBeInTheDocument()
    })

    it('no handle shows a secondary dash', () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member', github_login: null })]
      renderPage()
      // Email and Telegram (05.1-15) also show a dash for Boris, so read the GitHub cell.
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      const githubCell = within(rowFor('Boris')).getAllByRole('cell')[headers.indexOf('GitHub')]
      const dash = within(githubCell).getByText('—')
      expect(dash.closest('.ant-typography')).toHaveClass('ant-typography-secondary')
    })

    it('a login that fails GitHub\'s rule is text, never a link (T-04-44)', () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member', github_login: 'evil/../x', github_linked: true })]
      renderPage()
      const row = rowFor('Boris')
      expect(within(row).getByText('@evil/../x')).toBeInTheDocument()
      expect(within(row).queryByRole('link')).not.toBeInTheDocument()
    })

    it('the footnote under the table explains the built-in GitHub account', () => {
      renderPage()
      expect(
        screen.getByText(
          "Work from GitHub accounts that aren't mapped to anyone is credited to the built-in GitHub account. It can't log in and isn't listed here.",
        ),
      ).toBeInTheDocument()
    })
  })

  describe('Email and Telegram columns (U25, U28)', () => {
    const UNCONFIRMED_TIP = 'Not confirmed yet. Signing in with an email link sent to it confirms it.'

    const rowFor = (name: string) =>
      screen.getAllByRole('row').find((r) => within(r).queryByText(name)) as HTMLElement

    const cell = (row: HTMLElement, header: string) => {
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      return within(row).getAllByRole('cell')[headers.indexOf(header)]
    }

    const boris = (over: Partial<User> = {}) =>
      user({ id: 2, name: 'Boris', username: 'boris', role: 'member', ...over })

    it('Email follows Username, Telegram follows Email, and the table scrolls inside itself at 1300', () => {
      renderPage()
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      expect(headers.indexOf('Email')).toBe(headers.indexOf('Username') + 1)
      expect(headers.indexOf('Telegram')).toBe(headers.indexOf('Email') + 1)
      expect(screen.getByRole('table')).toHaveStyle({ width: '1300px' })
    })

    it('no email and no Telegram show a secondary dash in both columns', () => {
      listState.data = [me, boris({ email: null, email_verified: false, telegram_handle: null })]
      renderPage()
      const row = rowFor('Boris')
      for (const header of ['Email', 'Telegram']) {
        const dash = within(cell(row, header)).getByText('—')
        expect(dash.closest('.ant-typography')).toHaveClass('ant-typography-secondary')
      }
    })

    it('a confirmed email is the address with its full title and no tag', () => {
      listState.data = [me, boris({ email: 'boris@example.com', email_verified: true })]
      renderPage()
      const emailCell = cell(rowFor('Boris'), 'Email')
      expect(within(emailCell).getByText('boris@example.com')).toBeInTheDocument()
      expect(emailCell.querySelector('[title="boris@example.com"]')).not.toBeNull()
      expect(within(emailCell).queryByText('unconfirmed')).not.toBeInTheDocument()
    })

    it('an unconfirmed email carries the warning tag with its tooltip', async () => {
      listState.data = [me, boris({ email: 'boris@example.com', email_verified: false })]
      renderPage()
      const emailCell = cell(rowFor('Boris'), 'Email')
      expect(within(emailCell).getByText('boris@example.com')).toBeInTheDocument()
      const tag = within(emailCell).getByText('unconfirmed')
      expect(tag.closest('.ant-tag')).toHaveClass('ant-tag-warning')
      fireEvent.mouseEnter(tag)
      expect(await screen.findByText(UNCONFIRMED_TIP)).toBeInTheDocument()
    })

    it('a valid Telegram handle links to t.me in a new tab', () => {
      listState.data = [me, boris({ telegram_handle: 'ivan_petrov' })]
      renderPage()
      const link = within(cell(rowFor('Boris'), 'Telegram')).getByRole('link', { name: '@ivan_petrov' })
      expect(link).toHaveAttribute('href', 'https://t.me/ivan_petrov')
      expect(link).toHaveAttribute('target', '_blank')
      expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    })

    it('a handle that fails the client rule is text, never a link (T-05.1-54)', () => {
      listState.data = [me, boris({ telegram_handle: 'evil/../x' })]
      renderPage()
      const telegramCell = cell(rowFor('Boris'), 'Telegram')
      expect(within(telegramCell).getByText('@evil/../x')).toBeInTheDocument()
      expect(within(telegramCell).queryByRole('link')).not.toBeInTheDocument()
    })

    it('a name with markup renders as literal text in the table (T-05.1-53)', () => {
      const evil = '<img src=x onerror=alert(1)>'
      listState.data = [me, boris({ name: evil })]
      renderPage()
      expect(screen.getByText(evil)).toBeInTheDocument()
      expect(document.querySelector('img[src="x"]')).toBeNull()
    })
  })

  describe('Registration link (D-27, U18, Interaction Contract 8)', () => {
    const URL_TEXT = `${window.location.origin}/group12`
    const fetchSpy = vi.fn()

    const stubClipboard = (writeText: ReturnType<typeof vi.fn>) =>
      Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })

    beforeEach(() => {
      fetchSpy.mockReset()
      vi.stubGlobal('fetch', fetchSpy)
    })

    afterEach(() => {
      vi.unstubAllGlobals()
      Reflect.deleteProperty(navigator, 'clipboard')
    })

    const onboardingAlert = () => screen.getByText("You're the only one here").closest('.ant-alert') as HTMLElement
    const footnote = () => screen.getByTestId('registration-footnote')

    it('the onboarding Alert points at the registration link instead of hand-made accounts', () => {
      renderPage()
      expect(
        within(onboardingAlert()).getByText(
          'Send your team the registration link. Anyone in the ulbi-project-group-12 GitHub organization can register there and joins as a member. You can also create accounts for them.',
        ),
      ).toBeInTheDocument()
      const action = within(onboardingAlert()).getByRole('button', { name: /Copy registration link/ })
      expect(action).toHaveClass('ant-btn-sm')
      expect(action).toHaveClass('ant-btn-default')
      expect(action.querySelector('.anticon-copy')).not.toBeNull()
    })

    it('copying from the Alert writes {origin}/group12, toasts, and makes no request', async () => {
      const writeText = vi.fn().mockResolvedValue(undefined)
      stubClipboard(writeText)
      renderPage()
      fireEvent.click(within(onboardingAlert()).getByRole('button', { name: /Copy registration link/ }))
      expect(await screen.findByText('Registration link copied')).toBeInTheDocument()
      expect(writeText).toHaveBeenCalledWith(URL_TEXT)
      expect(within(footnote()).getByText(URL_TEXT)).toBeInTheDocument()
      expect(fetchSpy).not.toHaveBeenCalled()
    })

    it('the footnote always shows the URL in code text with its own copy button', async () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member' })]
      const writeText = vi.fn().mockResolvedValue(undefined)
      stubClipboard(writeText)
      renderPage()
      expect(screen.queryByText("You're the only one here")).not.toBeInTheDocument()
      expect(footnote()).toHaveTextContent(
        `Teammates in the ulbi-project-group-12 GitHub organization can register themselves at ${URL_TEXT}`,
      )
      const code = within(footnote()).getByText(URL_TEXT)
      expect(code.closest('code')).not.toBeNull()
      const button = within(footnote()).getByRole('button', { name: /Copy registration link/ })
      expect(button).toHaveClass('ant-btn-link')
      expect(button).toHaveClass('ant-btn-sm')
      fireEvent.click(button)
      expect(await screen.findByText('Registration link copied')).toBeInTheDocument()
      expect(writeText).toHaveBeenCalledWith(URL_TEXT)
      expect(fetchSpy).not.toHaveBeenCalled()
    })
  })

  describe('Unmapped GitHub accounts (U20)', () => {
    it('is not rendered when no account is unmapped', () => {
      renderPage()
      expect(screen.queryByText('Unmapped GitHub accounts')).not.toBeInTheDocument()
    })

    it('sits above the users table when there are unmapped accounts', () => {
      unmappedRows = [
        {
          id: 7,
          login: 'ivan-dev',
          last_seen: new Date().toISOString(),
          sample_ref: 'feat/UL-42-login',
          suggestions: [],
        },
      ]
      renderPage()
      const title = screen.getByText('Unmapped GitHub accounts')
      const table = document.querySelector('.ant-table')!
      expect(title.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(screen.getByRole('link', { name: '@ivan-dev' })).toBeInTheDocument()
    })
  })
})
