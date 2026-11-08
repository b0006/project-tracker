import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetGithubStatusQuery } from '@/entities/GitHub'
import {
  authReducer,
  setUser,
  useListUsersQuery,
  usePatchUserMutation,
  type User,
} from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { UnmappedAccountsPanel } from './UnmappedAccountsPanel'

// AntD's Select / message measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const person = (over: Partial<User> & { id: number; name: string }): User =>
  ({
    username: over.name.split(' ')[0].toLowerCase(),
    role: 'member',
    is_active: true,
    must_change_password: false,
    avatar_color: null,
    github_login: null,
    github_linked: false,
    ...over,
  }) as User

const LENA = person({ id: 1, name: 'Lena Lead', role: 'lead' })
const IVAN = person({ id: 3, name: 'Ivan Petrov' })
const OLGA = person({ id: 4, name: 'Olga Smirnova', github_login: 'olga-old' })
const MAX = person({ id: 5, name: 'Max Gone', is_active: false })

const suggestion = (u: User) => ({
  user_id: u.id,
  name: u.name,
  username: u.username,
  github_login: u.github_login ?? null,
})

type Row = {
  id: number
  login: string
  last_seen: string
  sample_ref: string | null
  suggestions: ReturnType<typeof suggestion>[]
}

const account = (over: Partial<Row> = {}): Row => ({
  id: 7,
  login: 'ivan-dev',
  last_seen: new Date().toISOString(),
  sample_ref: 'feat/UL-42-login',
  suggestions: [suggestion(IVAN)],
  ...over,
})

const status = {
  last_delivery: null,
  org: 'ulbi-project-group-12',
  queue: { queued: 0, processing: 0, dead: 0 },
  sweep_configured: false,
  token_configured: false,
  unmapped_count: 1,
  webhook_configured: true,
  worker: { last_seen_at: null, age_seconds: null, healthy: false },
}

// One in-memory server: the unmapped list, the users list and the answers to the writes.
let unmapped: Row[] = []
let users: User[] = []
let answer: Record<string, () => Response> = {}

const fetchMock = vi.fn()
const pathOf = (input: unknown) => new URL((input as Request).url).pathname
const methodOf = (input: unknown) => (input as Request).method
const calls = (method: string, suffix: string) =>
  fetchMock.mock.calls.filter(
    ([input]) => methodOf(input) === method && pathOf(input).endsWith(suffix),
  )

const route = (input: unknown): Response | Promise<Response> => {
  const key = `${methodOf(input)} ${pathOf(input).replace(/^.*\/api\/v1/, '')}`
  if (answer[key]) return answer[key]()
  if (key === 'GET /github/unmapped') return json(200, unmapped)
  if (key === 'GET /users') return json(200, users)
  if (key === 'GET /github/status') return json(200, status)
  return json(404, { detail: 'Not found', code: 'not_found' })
}

const makeStore = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(LENA))
  return store
}

// The Users page also holds the users list and (through the handle modal) the GitHub status.
const Subscribers = () => {
  useListUsersQuery()
  useGetGithubStatusQuery()
  return null
}

let patchUser: ReturnType<typeof usePatchUserMutation>[0] | undefined
const HandleSaver = () => {
  ;[patchUser] = usePatchUserMutation()
  return null
}

const renderPanel = () => {
  const store = makeStore()
  render(
    <Provider store={store}>
      <App>
        <UnmappedAccountsPanel />
        <Subscribers />
        <HandleSaver />
      </App>
    </Provider>,
  )
  return store
}

const card = () => screen.findByText('Unmapped GitHub accounts')

describe('UnmappedAccountsPanel', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    fetchMock.mockImplementation(route)
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
    unmapped = [account()]
    users = [LENA, IVAN, OLGA, MAX]
    answer = {}
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('renders nothing when there are no undismissed unmapped accounts', async () => {
    unmapped = []
    renderPanel()
    await waitFor(() => expect(calls('GET', '/github/unmapped')).toHaveLength(1))
    // Let the empty answer land before asserting the card stayed away.
    await waitFor(() => expect(calls('GET', '/github/status')).toHaveLength(1))
    expect(screen.queryByText('Unmapped GitHub accounts')).toBeNull()
  })

  it('lists each account with its initials, profile link, last seen line and suggestions', async () => {
    unmapped = [
      account(),
      account({
        id: 8,
        login: 'stranger',
        sample_ref: null,
        last_seen: new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString(),
        suggestions: [],
      }),
    ]
    renderPanel()
    expect(await card()).toBeInTheDocument()
    expect(
      screen.getByText(
        'These accounts moved tickets, credited to GitHub. Map each one to a teammate so new work is credited to them. Past activity stays credited to GitHub.',
      ),
    ).toBeInTheDocument()

    const link = screen.getByRole('link', { name: '@ivan-dev' })
    expect(link).toHaveAttribute('href', 'https://github.com/ivan-dev')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByText('last seen today · feat/UL-42-login')).toBeInTheDocument()
    expect(screen.getByText('last seen yesterday')).toBeInTheDocument()

    const map = screen.getByRole('button', { name: 'Map @ivan-dev to Ivan Petrov' })
    expect(map).toHaveTextContent('Map to Ivan Petrov')
    expect(screen.getByText('No likely match.')).toBeInTheDocument()
    // Initials only: no GitHub avatar image anywhere (U12, T-04-56).
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByText('I')).toBeInTheDocument()
    expect(screen.getByText('S')).toBeInTheDocument()
  })

  it('shows at most three Map to buttons, in server order', async () => {
    const extra = person({ id: 9, name: 'Nina Extra' })
    unmapped = [account({ suggestions: [IVAN, OLGA, LENA, extra].map(suggestion) })]
    renderPanel()
    await card()
    const buttons = screen.getAllByRole('button', { name: /^Map @ivan-dev to / })
    expect(buttons.map((b) => b.textContent)).toEqual([
      'Map to Ivan Petrov',
      'Map to Olga Smirnova',
      'Map to Lena Lead',
    ])
  })

  it('a login that fails the GitHub rule is plain text, never a link', async () => {
    unmapped = [account({ login: 'bad login', suggestions: [] })]
    renderPanel()
    await card()
    expect(screen.getByText('@bad login')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: '@bad login' })).toBeNull()
  })

  it('maps in one click when the teammate has no handle, then the row leaves', async () => {
    answer['POST /github/unmapped/7/map'] = () => {
      unmapped = []
      return json(200, { ...IVAN, github_login: 'ivan-dev', github_linked: true })
    }
    renderPanel()
    await card()
    await waitFor(() => expect(calls('GET', '/github/status')).toHaveLength(1))
    await waitFor(() => expect(calls('GET', '/users')).toHaveLength(1))

    fireEvent.click(screen.getByRole('button', { name: 'Map @ivan-dev to Ivan Petrov' }))

    await waitFor(() => expect(calls('POST', '/github/unmapped/7/map')).toHaveLength(1))
    const req = calls('POST', '/github/unmapped/7/map')[0][0] as Request
    expect(await req.clone().json()).toEqual({ user_id: 3 })
    // No confirm for a teammate without a handle.
    expect(screen.queryByText(/Replace .* GitHub handle\?/)).toBeNull()
    expect(
      await screen.findByText(
        '@ivan-dev is now mapped to Ivan Petrov. Their next GitHub activity is credited to them.',
      ),
    ).toBeInTheDocument()
    // The unmapped list, the users table and the GitHub status all refetch.
    await waitFor(() => expect(calls('GET', '/github/unmapped')).toHaveLength(2))
    await waitFor(() => expect(calls('GET', '/users')).toHaveLength(2))
    await waitFor(() => expect(calls('GET', '/github/status')).toHaveLength(2))
    await waitFor(() => expect(screen.queryByText('Unmapped GitHub accounts')).toBeNull())
  })

  it('maps in one click when the teammate already has this same handle', async () => {
    const same = { ...suggestion(IVAN), github_login: 'Ivan-Dev' }
    unmapped = [account({ suggestions: [same] })]
    answer['POST /github/unmapped/7/map'] = () => json(200, IVAN)
    renderPanel()
    await card()
    fireEvent.click(screen.getByRole('button', { name: 'Map @ivan-dev to Ivan Petrov' }))
    await waitFor(() => expect(calls('POST', '/github/unmapped/7/map')).toHaveLength(1))
    expect(screen.queryByText(/Replace .* GitHub handle\?/)).toBeNull()
  })

  it('saving a handle elsewhere on the page refetches the unmapped list and the GitHub status', async () => {
    answer['PATCH /users/3'] = () => {
      unmapped = []
      return json(200, { ...IVAN, github_login: 'ivan-dev' })
    }
    renderPanel()
    await card()
    await waitFor(() => expect(calls('GET', '/github/status')).toHaveLength(1))

    await patchUser!({ userId: 3, userPatchRequest: { github_login: 'ivan-dev' } })

    await waitFor(() => expect(calls('GET', '/github/unmapped')).toHaveLength(2))
    await waitFor(() => expect(calls('GET', '/github/status')).toHaveLength(2))
    await waitFor(() => expect(screen.queryByText('Unmapped GitHub accounts')).toBeNull())
  })

  it('keeps each row in its own list item', async () => {
    unmapped = [account(), account({ id: 8, login: 'other-dev', suggestions: [] })]
    renderPanel()
    await card()
    const rows = screen.getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByRole('link', { name: '@ivan-dev' })).toBeInTheDocument()
    expect(within(rows[1]).getByRole('link', { name: '@other-dev' })).toBeInTheDocument()
  })
})
