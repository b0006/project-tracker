import { configureStore } from '@reduxjs/toolkit'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, theme } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { UsersPage } from './UsersPage'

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

const renderPage = (path = '/users') => {
  const store = configureStore({ reducer: { auth: authReducer } })
  store.dispatch(setUser(me))
  const tree = () => (
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <UsersPage />
        </App>
      </MemoryRouter>
    </Provider>
  )
  const view = render(tree())
  // The list hook reads `listState` on every render, so a rerender stands in for a (re)fetch.
  return { rerender: () => view.rerender(tree()) }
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

  describe('Role column (08 UI-SPEC §2)', () => {
    const SUB_LEAD_TIP = 'A member who can assign tickets to anyone. Only a lead can change this.'
    const rowFor = (name: string) =>
      screen.getAllByRole('row').find((r) => within(r).queryByText(name)) as HTMLElement

    it('a member with can_assign shows one outlined purple sub-lead tag with its tooltip, not member', async () => {
      listState.data = [me, user({ id: 2, name: 'Boris', username: 'boris', role: 'member', can_assign: true })]
      renderPage()
      const row = rowFor('Boris')
      const tag = within(row).getByText('sub-lead').closest('.ant-tag') as HTMLElement
      expect(tag).toHaveClass('ant-tag-purple')
      expect(tag).toHaveClass('ant-tag-outlined')
      expect(within(row).queryByText('member')).not.toBeInTheDocument()
      fireEvent.mouseEnter(tag)
      expect(await screen.findByText(SUB_LEAD_TIP)).toBeInTheDocument()
    })

    it('a lead with can_assign shows only lead', () => {
      listState.data = [
        me,
        user({ id: 2, name: 'Boris', username: 'boris', role: 'lead', can_assign: true }),
      ]
      renderPage()
      const row = rowFor('Boris')
      expect(within(row).getByText('lead')).toBeInTheDocument()
      expect(within(row).queryByText('sub-lead')).not.toBeInTheDocument()
      expect(within(row).queryByText('member')).not.toBeInTheDocument()
    })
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

    it('Email follows Username, Telegram follows Email, and the table scrolls inside itself at 1340', () => {
      renderPage()
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      expect(headers.indexOf('Email')).toBe(headers.indexOf('Username') + 1)
      expect(headers.indexOf('Telegram')).toBe(headers.indexOf('Email') + 1)
      expect(screen.getByRole('table')).toHaveStyle({ width: '1340px' })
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

    // Phase 6 D-24 (gate amendment), D-31, T21: who the tracker's bot can reach.
    const LINKED_TIP = "Gets Telegram messages from the tracker's bot."

    it('a linked user with a handle shows the handle, then the neutral linked tag with its tooltip', async () => {
      listState.data = [me, boris({ telegram_handle: 'ivan_petrov', telegram_linked: true })]
      renderPage()
      const telegramCell = cell(rowFor('Boris'), 'Telegram')
      const link = within(telegramCell).getByRole('link', { name: '@ivan_petrov' })
      const tag = within(telegramCell).getByText('linked').closest('.ant-tag') as HTMLElement
      expect(tag).not.toBeNull()
      expect(tag.className).not.toMatch(/ant-tag-(success|warning|error|processing|blue|green)/)
      expect(tag.querySelector('.anticon-send')).not.toBeNull()
      // The handle comes first, the tag after it, inside one wrapping Space.
      expect(link.compareDocumentPosition(tag) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(telegramCell.querySelector('.ant-space')).not.toBeNull()
      fireEvent.mouseEnter(tag)
      expect(await screen.findByText(LINKED_TIP)).toBeInTheDocument()
    })

    it('a linked user without a handle shows only the tag, with no dash', () => {
      listState.data = [me, boris({ telegram_handle: null, telegram_linked: true })]
      renderPage()
      const telegramCell = cell(rowFor('Boris'), 'Telegram')
      expect(within(telegramCell).getByText('linked')).toBeInTheDocument()
      expect(within(telegramCell).queryByText('—')).not.toBeInTheDocument()
      expect(within(telegramCell).queryByRole('link')).not.toBeInTheDocument()
    })

    it('an unlinked user is unchanged: the handle or the dash, and no tag', () => {
      listState.data = [
        me,
        boris({ telegram_handle: 'ivan_petrov', telegram_linked: false }),
        user({ id: 3, name: 'Clara', username: 'clara', role: 'member', telegram_handle: null }),
      ]
      renderPage()
      const borisCell = cell(rowFor('Boris'), 'Telegram')
      expect(within(borisCell).getByRole('link', { name: '@ivan_petrov' })).toBeInTheDocument()
      expect(within(borisCell).queryByText('linked')).not.toBeInTheDocument()
      expect(borisCell.querySelector('.ant-space')).toBeNull()
      const claraCell = cell(rowFor('Clara'), 'Telegram')
      expect(within(claraCell).getByText('—')).toBeInTheDocument()
      expect(within(claraCell).queryByText('linked')).not.toBeInTheDocument()
    })

    it('the linked tag also follows a handle that is text, not a link', () => {
      listState.data = [me, boris({ telegram_handle: 'evil/../x', telegram_linked: true })]
      renderPage()
      const telegramCell = cell(rowFor('Boris'), 'Telegram')
      expect(within(telegramCell).getByText('@evil/../x')).toBeInTheDocument()
      expect(within(telegramCell).queryByRole('link')).not.toBeInTheDocument()
      expect(within(telegramCell).getByText('linked')).toBeInTheDocument()
    })

    it('the Telegram column is 190 px wide', () => {
      renderPage()
      const cols = Array.from(document.querySelectorAll('colgroup col')) as HTMLElement[]
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      expect(cols[headers.indexOf('Telegram')]).toHaveStyle({ width: '190px' })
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

    it('a refused clipboard toasts the copy-failed line and the URL stays in the footnote', async () => {
      stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
      renderPage()
      fireEvent.click(within(onboardingAlert()).getByRole('button', { name: /Copy registration link/ }))
      expect(
        await screen.findByText("Couldn't copy. Select the link and copy it by hand."),
      ).toBeInTheDocument()
      expect(screen.queryByText('Registration link copied')).not.toBeInTheDocument()
      expect(within(footnote()).getByText(URL_TEXT)).toBeInTheDocument()
      expect(fetchSpy).not.toHaveBeenCalled()
    })
  })

  describe('Self-registered rows (D-27, U26)', () => {
    const LAST_WEEK = '2026-11-02T10:15:00Z'
    const nameCell = (name: string) => {
      const row = screen.getAllByRole('row').find((r) => within(r).queryByText(name)) as HTMLElement
      const headers = screen.getAllByRole('columnheader').map((h) => h.textContent)
      return within(row).getAllByRole('cell')[headers.indexOf('Name')]
    }

    it('a self-registered row has a 12px secondary "Registered themselves on {date}" line; others keep one line', () => {
      listState.data = [
        me,
        user({ id: 7, name: 'Ivan', username: 'ivan', role: 'member', self_registered_at: LAST_WEEK }),
        user({ id: 2, name: 'Boris', username: 'boris', role: 'member', self_registered_at: null }),
      ]
      renderPage()
      const line = within(nameCell('Ivan')).getByText(
        `Registered themselves on ${formatTimestamp(LAST_WEEK)}`,
      )
      expect(line.closest('.ant-typography')).toHaveClass('ant-typography-secondary')
      expect(line.closest('.ant-typography')).toHaveStyle({
        fontSize: `${theme.getDesignToken().fontSizeSM}px`,
      })
      expect(within(nameCell('Boris')).queryByText(/Registered themselves/)).not.toBeInTheDocument()
      expect(within(nameCell('Lena Lead')).queryByText(/Registered themselves/)).not.toBeInTheDocument()
    })

    it('a registration from today still names the day, never "on 16:20"', () => {
      const today = new Date().toISOString()
      listState.data = [me, user({ id: 7, name: 'Ivan', username: 'ivan', role: 'member', self_registered_at: today })]
      renderPage()
      const line = within(nameCell('Ivan')).getByText(/^Registered themselves on /)
      expect(line.textContent).not.toBe(`Registered themselves on ${formatTimestamp(today)}`)
      expect(line.textContent).toBe(`Registered themselves on ${formatTimestamp(today, new Date(0))}`)
    })

    it('a name with markup on a self-registered row renders as literal text (T-05.1-53)', () => {
      const evil = '<img src=x onerror=alert(1)>'
      listState.data = [me, user({ id: 7, name: evil, username: 'ivan', role: 'member', self_registered_at: LAST_WEEK })]
      renderPage()
      expect(screen.getByText(evil)).toBeInTheDocument()
      expect(within(nameCell(evil)).getByText(/^Registered themselves on /)).toBeInTheDocument()
      expect(document.querySelector('img[src="x"]')).toBeNull()
    })
  })

  describe('?user=<id> highlight (D-21, D-32, U27)', () => {
    const scrolled: Element[] = []
    const scrollIntoView = vi.fn(function (this: Element) {
      scrolled.push(this)
    })
    const team = () => [
      me,
      user({ id: 7, name: 'Ivan', username: 'ivan', role: 'member', self_registered_at: '2026-11-02T10:15:00Z' }),
      user({ id: 2, name: 'Boris', username: 'boris', role: 'member' }),
    ]
    const rowOf = (id: number) => document.querySelector(`tr[data-row-key="${id}"]`) as HTMLElement
    const tint = () => theme.getDesignToken().colorPrimaryBg
    const tinted = () =>
      Array.from(document.querySelectorAll<HTMLElement>('tbody tr')).filter((r) => r.style.background !== '')

    beforeEach(() => {
      scrolled.length = 0
      scrollIntoView.mockClear()
      Element.prototype.scrollIntoView = scrollIntoView as unknown as Element['scrollIntoView']
    })

    afterEach(() => {
      Reflect.deleteProperty(Element.prototype, 'scrollIntoView')
    })

    it('/users?user=7 tints that row and scrolls it into view once after the first load, also after a refetch', () => {
      listState = { data: undefined, isFetching: true, isError: false }
      const { rerender } = renderPage('/users?user=7')
      expect(scrollIntoView).not.toHaveBeenCalled()

      listState = { data: team(), isFetching: false, isError: false }
      rerender()
      expect(rowOf(7)).toHaveStyle({ backgroundColor: tint() })
      expect(rowOf(2)).not.toHaveStyle({ backgroundColor: tint() })
      expect(tinted()).toEqual([rowOf(7)])
      expect(scrollIntoView).toHaveBeenCalledTimes(1)
      expect(scrollIntoView).toHaveBeenCalledWith({ block: 'center' })
      expect(scrolled[0]).toBe(rowOf(7))

      // A refetch brings a new list: the tint stays, the scroll does not repeat.
      listState = { data: team(), isFetching: true, isError: false }
      rerender()
      listState = { data: team(), isFetching: false, isError: false }
      rerender()
      expect(rowOf(7)).toHaveStyle({ backgroundColor: tint() })
      expect(scrollIntoView).toHaveBeenCalledTimes(1)
    })

    it('/users?user=999 (no such row) highlights nothing and scrolls nothing', () => {
      listState.data = team()
      expect(() => renderPage('/users?user=999')).not.toThrow()
      expect(screen.getByText('Ivan')).toBeInTheDocument()
      expect(tinted()).toEqual([])
      expect(scrollIntoView).not.toHaveBeenCalled()
    })

    it('/users?user=abc, and digits with junk, highlight nothing and scroll nothing (T-05.1-71)', () => {
      listState.data = team()
      for (const path of ['/users?user=abc', '/users?user=7abc', '/users?user=7.0', '/users?user=']) {
        expect(() => renderPage(path)).not.toThrow()
        expect(tinted()).toEqual([])
        expect(scrollIntoView).not.toHaveBeenCalled()
        cleanup()
      }
    })

    it('a lead reaches the self-registered member from the bell link and can still deactivate them (AUTH-PL-06)', async () => {
      listState.data = team()
      renderPage('/users?user=7')
      const row = rowOf(7)
      expect(row).toHaveStyle({ backgroundColor: tint() })
      fireEvent.click(within(row).getByRole('button', { name: 'Actions for Ivan' }))
      fireEvent.click(await screen.findByText('Deactivate'))
      expect(
        await screen.findByText('Deactivate Ivan?', { selector: '.ant-modal-confirm-title' }),
      ).toBeInTheDocument()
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
