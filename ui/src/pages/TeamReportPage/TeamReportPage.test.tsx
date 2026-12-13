import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { TeamReportPage } from './TeamReportPage'

// The Team chat line has its own tests (features/ConnectTeamChat); here only its place and the
// state of the query the page hands it.
vi.mock('@/features/ConnectTeamChat', () => ({
  TeamChatLine: ({ teamChat }: { teamChat: { data?: unknown; isError: boolean } }) => (
    <div data-testid="team-chat-line">
      {teamChat.data ? 'team chat loaded' : teamChat.isError ? 'team chat failed' : 'team chat loading'}
    </div>
  ),
}))

// The report copy is language-aware; these tests assert the English wording.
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

// AntD's Select and Typography measure themselves; jsdom has no ResizeObserver.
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

const W46 = { key: '2026-W46', first_day: '2026-11-09', last_day: '2026-11-13' }

const CYCLE_W46 = {
  id: 46,
  key: '2026-W46',
  iso_year: 2026,
  iso_week: 46,
  status: 'active',
  starts_at: '2026-11-08T21:00:00Z',
  ends_at: '2026-11-15T21:00:00Z',
  first_day: '2026-11-09',
  last_day: '2026-11-13',
  closed_at: null,
  is_current: true,
  is_next: false,
  summary: null,
}

// Line breaks, a trailing space and «» quotes: the copy must keep every byte.
const TEAM_TEXT =
  'Еженедельный отчёт · 2026-W46 (9–13 ноября)\n\nЛена (@lena)\nЧто сделано:\n- UL-3 Login page \nСложности:\nНет'

const team = (over: Record<string, unknown> = {}) => ({
  cycle: W46,
  week: 'current',
  editable: true,
  submitted: 6,
  expected: 8,
  missing: [
    { id: 5, username: 'petya', name: 'Petya', avatar_color: null, has_draft: true },
    { id: 6, username: 'vasya', name: 'Vasya', avatar_color: null, has_draft: false },
  ],
  team_text: TEAM_TEXT,
  ...over,
})

type Handler = (
  path: string,
  init: { method: string; body: Record<string, unknown> | undefined; search: string },
) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; search: string; body: unknown }[] = []

const serve = (handler: Handler = () => undefined) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const method = req.method
    const text = method === 'GET' ? '' : await req.clone().text()
    const body = text ? JSON.parse(text) : undefined
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method, path, search: url.search, body })
    const res = handler(path, { method, body, search: url.search })
    if (res) return res
    if (path === '/reports/team') return json(200, team())
    if (path === '/cycles') return json(200, { items: [] })
    if (path === '/cycles/current') {
      return json(200, { cycle: CYCLE_W46, tickets: [], counts: { tickets: 0, done: 0, unassigned: 0 } })
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path = '/report/team') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'lead',
      name: 'Lead',
      role: 'lead',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <App>
          <Routes>
            <Route path={RoutePaths.teamReport} element={<TeamReportPage />} />
            <Route path={RoutePaths.report} element={<div>My report page</div>} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
  Reflect.deleteProperty(navigator, 'clipboard')
})

describe('TeamReportPage', () => {
  it('shows "6/8 submitted" for this week and copies the server text byte for byte', async () => {
    serve()
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderAt()

    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Team report' })).toBeInTheDocument()
    expect(screen.getByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    const gets = requests.filter((r) => r.path === '/reports/team')
    expect(gets[0].search).toBe('?cycle=current')

    fireEvent.click(screen.getByRole('button', { name: /Copy team report/ }))
    expect(
      await screen.findByText('Team report copied. Paste it into «Еженедельные отчёты».'),
    ).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledTimes(1)
    expect(writeText).toHaveBeenCalledWith(TEAM_TEXT)
  })
})

const W45 = { key: '2026-W45', first_day: '2026-11-02', last_day: '2026-11-06' }
const W44 = { key: '2026-W44', first_day: '2026-10-26', last_day: '2026-10-30' }

const location = () => screen.getByTestId('location').textContent
const teamGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/reports/team')
const draftPosts = () => requests.filter((r) => r.method === 'POST' && r.path === '/reports/team/drafts')
const channelText = () =>
  Array.from(document.querySelectorAll('.ant-typography')).find((el) => el.textContent === TEAM_TEXT)

describe('TeamReportPage: states', () => {
  it('shows a Skeleton in both cards on first load', async () => {
    serve((path) => (path === '/reports/team' ? undefined : undefined))
    fetchMock.mockImplementation(() => new Promise<Response>(() => {}))
    renderAt()
    await waitFor(() => expect(document.querySelectorAll('.ant-card .ant-skeleton')).toHaveLength(2))
    expect(screen.getByText('Submissions')).toBeInTheDocument()
    expect(screen.getByText('Channel text')).toBeInTheDocument()
  })

  it('shows the load error with Reload team report', async () => {
    let fail = true
    serve((path) =>
      path === '/reports/team' && fail ? json(500, { detail: 'boom', code: 'internal' }) : undefined,
    )
    renderAt()
    expect(await screen.findByText("Couldn't load the team report.")).toBeInTheDocument()
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload team report' }))
    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    expect(teamGets().length).toBeGreaterThanOrEqual(2)
  })

  it('lists the missing members with Draft started / No draft yet and warns in the helper', async () => {
    serve()
    renderAt()
    expect(await screen.findByText('Not submitted yet:')).toBeInTheDocument()
    expect(screen.getByText('Petya')).toBeInTheDocument()
    expect(screen.getByText('Vasya')).toBeInTheDocument()
    expect(screen.getByText('Draft started')).toBeInTheDocument()
    expect(screen.getByText('No draft yet')).toBeInTheDocument()
    expect(
      screen.getByText(/2 people haven't submitted yet\. Copying now leaves them out\./),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/This is the text for «Еженедельные отчёты»\. It includes only submitted reports\./),
    ).toBeInTheDocument()
    expect(channelText()).toBeTruthy()
  })

  // R2-WR-04: a week after this one is 422 invalid_cycle_key, never "check your connection".
  it('a week after this one says so and offers Show this week', async () => {
    serve((path) =>
      path === '/reports/team'
        ? json(422, { detail: 'Reports exist only for this week and earlier.', code: 'invalid_cycle_key' })
        : undefined,
    )
    renderAt('/report/team?cycle=2026-W50')
    expect(
      await screen.findByText(
        'There is no team report for that week yet. Reports exist only for this week and earlier.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load the team report.")).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show this week' }))
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/report/team'))
  })

  it('pluralises the helper for one missing person', async () => {
    serve((path) =>
      path === '/reports/team'
        ? json(200, team({ submitted: 7, missing: [team().missing[1]] }))
        : undefined,
    )
    renderAt()
    expect(
      await screen.findByText(/1 person hasn't submitted yet\. Copying now leaves them out\./),
    ).toBeInTheDocument()
  })

  it('says everyone submitted, with a success check icon', async () => {
    serve((path) =>
      path === '/reports/team' ? json(200, team({ submitted: 8, missing: [] })) : undefined,
    )
    renderAt()
    expect(await screen.findByText('Everyone on the roster has submitted.')).toBeInTheDocument()
    expect(document.querySelector('.anticon-check-circle')).toBeTruthy()
    expect(screen.queryByText('Not submitted yet:')).toBeNull()
    expect(screen.queryByText(/haven't submitted yet/)).toBeNull()
  })

  it('explains an empty roster', async () => {
    serve((path) =>
      path === '/reports/team'
        ? json(200, team({ submitted: 0, expected: 0, missing: [] }))
        : undefined,
    )
    renderAt()
    expect(
      await screen.findByText("No members on the roster yet. Leads' reports still appear in the text."),
    ).toBeInTheDocument()
  })

  it('nobody submitted: Empty in the card and Copy disabled with "Nothing to copy yet."', async () => {
    serve((path) =>
      path === '/reports/team'
        ? json(200, team({ submitted: 0, team_text: '' }))
        : undefined,
    )
    renderAt()
    expect(
      await screen.findByText('Nobody has submitted a report for 2026-W46 yet.'),
    ).toBeInTheDocument()
    const copy = screen.getByRole('button', { name: /Copy team report/ })
    expect(copy).toBeDisabled()
    fireEvent.mouseEnter(copy.parentElement as HTMLElement)
    expect(await screen.findByText('Nothing to copy yet.')).toBeInTheDocument()
  })

  it('a refused clipboard shows the failure toast and keeps the text on screen', async () => {
    serve()
    stubClipboard(vi.fn().mockRejectedValue(new Error('denied')))
    renderAt()
    fireEvent.click(await screen.findByRole('button', { name: /Copy team report/ }))
    expect(
      await screen.findByText("Couldn't copy. Select the text below and copy it by hand."),
    ).toBeInTheDocument()
    expect(channelText()).toBeTruthy()
  })
})

describe('TeamReportPage: the Team chat line', () => {
  const channelCardBody = async () => {
    const title = await screen.findByText('Channel text')
    return title.closest('.ant-card')?.querySelector('.ant-card-body') as HTMLElement
  }

  it('sits first in the Channel text card and gets the loaded team chat', async () => {
    serve((path) =>
      path === '/telegram/team-chat'
        ? json(200, {
            enabled: true,
            bound: false,
            chat_title: null,
            thread: false,
            bound_by: null,
            bound_at: null,
            broken: false,
            last_error: null,
          })
        : undefined,
    )
    renderAt()
    expect(await screen.findByText('team chat loaded')).toBeInTheDocument()
    const body = await channelCardBody()
    expect(body.firstElementChild?.firstElementChild).toBe(screen.getByTestId('team-chat-line'))
    expect(requests.filter((r) => r.path === '/telegram/team-chat')).toHaveLength(1)
  })

  it('while the team chat loads, the card and Copy render as before', async () => {
    serve((path) => (path === '/telegram/team-chat' ? new Promise<Response>(() => {}) : undefined))
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderAt()
    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    expect(screen.getByTestId('team-chat-line')).toHaveTextContent('team chat loading')
    expect(channelText()).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Copy team report/ }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(TEAM_TEXT))
  })

  it('a failed team chat status leaves the card and Copy working', async () => {
    serve((path) =>
      path === '/telegram/team-chat' ? json(500, { detail: 'boom', code: 'internal' }) : undefined,
    )
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    renderAt()
    expect(await screen.findByText('team chat failed')).toBeInTheDocument()
    expect(channelText()).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Copy team report/ }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(TEAM_TEXT))
  })
})

describe('TeamReportPage: Create missing drafts', () => {
  it('creates the drafts, toasts and the rows switch to Draft started after the refetch', async () => {
    let created = false
    serve((path, { method }) => {
      if (path === '/reports/team/drafts' && method === 'POST') {
        created = true
        return json(200, { created: 1 })
      }
      if (path === '/reports/team' && created) {
        return json(200, team({ missing: team().missing.map((m) => ({ ...m, has_draft: true })) }))
      }
      return undefined
    })
    renderAt()
    const button = await screen.findByRole('button', { name: /Create missing drafts/ })
    fireEvent.click(button)
    fireEvent.click(button)
    expect(await screen.findByText('Created drafts for 1 person.')).toBeInTheDocument()
    expect(draftPosts()).toHaveLength(1)
    expect(draftPosts()[0].body).toEqual({ cycle: 'current' })
    await waitFor(() => expect(screen.getAllByText('Draft started')).toHaveLength(2))
    expect(screen.queryByText('No draft yet')).toBeNull()
    expect(screen.getByRole('button', { name: /Create missing drafts/ })).toBeDisabled()
  })

  it('is disabled with the reason when every missing member has a draft', async () => {
    serve((path) =>
      path === '/reports/team'
        ? json(200, team({ missing: team().missing.map((m) => ({ ...m, has_draft: true })) }))
        : undefined,
    )
    renderAt()
    const button = await screen.findByRole('button', { name: /Create missing drafts/ })
    expect(button).toBeDisabled()
    fireEvent.mouseEnter(button.parentElement as HTMLElement)
    expect(await screen.findByText('Everyone missing already has a draft.')).toBeInTheDocument()
  })

  it('shows it for last week', async () => {
    serve((path, { search }) => {
      if (path !== '/reports/team') return undefined
      if (search === '?cycle=previous') return json(200, team({ week: 'previous', cycle: W45 }))
      return json(200, team({ week: 'past', editable: false, cycle: W44 }))
    })
    renderAt('/report/team?cycle=previous')
    expect(await screen.findByRole('button', { name: /Create missing drafts/ })).toBeInTheDocument()
  })

  it('hides it for a past week', async () => {
    serve((path) =>
      path === '/reports/team' ? json(200, team({ week: 'past', editable: false, cycle: W44 })) : undefined,
    )
    renderAt('/report/team?cycle=2026-W44')
    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    expect(teamGets()[0].search).toBe('?cycle=2026-W44')
    expect(screen.queryByRole('button', { name: /Create missing drafts/ })).toBeNull()
  })
})

describe('TeamReportPage: weeks and links', () => {
  it('switches to last week through the week selector', async () => {
    serve((path, { search }) =>
      path === '/reports/team' && search === '?cycle=previous'
        ? json(200, team({ week: 'previous', cycle: W45 }))
        : undefined,
    )
    renderAt()
    expect(await screen.findByText('6/8 submitted')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Last week'))
    await waitFor(() => expect(location()).toBe('/report/team?cycle=previous'))
    expect(await screen.findByText('2026-W45 · Nov 2–6')).toBeInTheDocument()
    expect(teamGets().some((r) => r.search === '?cycle=previous')).toBe(true)
  })

  it('an invalid key shows the same warning as My report and sends nothing', async () => {
    serve()
    renderAt('/report/team?cycle=sprint')
    expect(
      await screen.findByText("That week isn't valid. Cycle keys look like 2026-W46."),
    ).toBeInTheDocument()
    expect(teamGets()).toHaveLength(0)
    fireEvent.click(screen.getByRole('button', { name: 'Show this week' }))
    await waitFor(() => expect(location()).toBe('/report/team'))
  })

  it('Open my report keeps the cycle param', async () => {
    serve((path) =>
      path === '/reports/team' ? json(200, team({ week: 'previous', cycle: W45 })) : undefined,
    )
    renderAt('/report/team?cycle=previous')
    fireEvent.click(await screen.findByRole('button', { name: 'Open my report' }))
    await waitFor(() => expect(location()).toBe('/report?cycle=previous'))
  })
})

// UI1-WR-03: a lead who comes back to the tab after members submit must not copy a stale text.
describe('TeamReportPage: refetch on focus', () => {
  it('refetches the team report when the window regains focus', async () => {
    serve()
    const store = renderAt()
    await waitFor(() => expect(teamGets()).toHaveLength(1))
    store.dispatch(rtkApi.internalActions.onFocus())
    await waitFor(() => expect(teamGets()).toHaveLength(2))
  })
})

describe('TeamReportPage: Post to team chat', () => {
  const CHAT = {
    enabled: true,
    bound: true,
    chat_title: 'Еженедельные отчёты',
    thread: false,
    bound_by: 'Lead',
    bound_at: '2026-11-06T13:20:00Z',
    broken: false,
    last_error: null,
  }
  const POST_PREVIEW = {
    applied: false,
    cycle_key: '2026-W46',
    chat_title: 'Еженедельные отчёты',
    text_sha256: 'c'.repeat(64),
    binding_gen: 3,
    parts: [{ text: TEAM_TEXT, chars: TEAM_TEXT.length }],
    submitted: 6,
    expected: 8,
    posted: null,
    queued: 0,
  }
  const telegramPosts = () =>
    requests.filter((r) => r.method === 'POST' && r.path === '/reports/team/telegram')
  const postButton = () => screen.findByRole('button', { name: /Post to team chat/ })
  const copyButton = () => screen.getByRole('button', { name: /Copy team report/ })
  const postedLine = () =>
    screen.findByText(
      (_, el) =>
        el?.tagName === 'SPAN' &&
        /^Posted to Еженедельные отчёты at .+\. If more people submit, you can post the updated report\.$/.test(
          el.textContent ?? '',
        ),
    )

  it('a bound chat makes Post the primary and Copy default; the post shows the Posted line', async () => {
    serve((path, { method, body }) => {
      if (path === '/telegram/team-chat') return json(200, CHAT)
      if (path === '/reports/team/telegram' && method === 'POST') {
        return json(200, body?.confirm ? { ...POST_PREVIEW, applied: true, queued: 1 } : POST_PREVIEW)
      }
      return undefined
    })
    renderAt()
    const post = await postButton()
    expect(post).toHaveClass('ant-btn-primary')
    expect(copyButton()).not.toHaveClass('ant-btn-primary')
    // Phone layout in jsdom (no breakpoint matches): stacked, block, primary first.
    expect(post).toHaveClass('ant-btn-block')
    expect(copyButton()).toHaveClass('ant-btn-block')
    expect(post.compareDocumentPosition(copyButton()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    fireEvent.click(post)
    // The page names the week by its key, never current / previous.
    await waitFor(() => expect(telegramPosts()[0]?.body).toEqual({ cycle: '2026-W46' }))
    expect(await screen.findByText('6 of 8 submitted. Posting now leaves the others out.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Post report' }))
    expect(await postedLine()).toBeInTheDocument()
    expect(telegramPosts()[1].body).toEqual({
      cycle: '2026-W46',
      text_sha256: 'c'.repeat(64),
      binding_gen: 3,
      confirm: true,
    })
    // The confirm refetches the team chat status (Contract 1: TeamChat invalidated).
    await waitFor(() =>
      expect(requests.filter((r) => r.path === '/telegram/team-chat').length).toBeGreaterThanOrEqual(2),
    )
  })

  it('a preview reporting the text as posted shows the Posted line after a reload', async () => {
    serve((path, { method }) => {
      if (path === '/telegram/team-chat') return json(200, CHAT)
      if (path === '/reports/team/telegram' && method === 'POST') {
        return json(200, {
          ...POST_PREVIEW,
          posted: { posted_at: '2026-11-13T13:05:00Z', posted_by: 'Lead', chat_title: 'Еженедельные отчёты' },
        })
      }
      return undefined
    })
    renderAt()
    fireEvent.click(await postButton())
    expect(await screen.findByText('This exact report is already in Еженедельные отчёты.')).toBeInTheDocument()
    expect(await postedLine()).toBeInTheDocument()
  })

  it("after Change, the Posted line from the server names the earlier post's chat, not the new one", async () => {
    serve((path, { method }) => {
      if (path === '/telegram/team-chat') return json(200, { ...CHAT, chat_title: 'Новый чат' })
      if (path === '/reports/team/telegram' && method === 'POST') {
        return json(200, {
          ...POST_PREVIEW,
          chat_title: 'Новый чат',
          posted: { posted_at: '2026-11-13T13:05:00Z', posted_by: 'Lead', chat_title: 'Еженедельные отчёты' },
        })
      }
      return undefined
    })
    renderAt()
    fireEvent.click(await postButton())
    expect(await postedLine()).toBeInTheDocument()
    expect(screen.queryByText(/^Posted to Новый чат/)).toBeNull()
  })

  it('without a bound chat Copy stays primary, first, and Post is disabled after it', async () => {
    serve((path) => (path === '/telegram/team-chat' ? json(200, { ...CHAT, bound: false, chat_title: null }) : undefined))
    renderAt()
    const post = await postButton()
    expect(post).toBeDisabled()
    expect(post).not.toHaveClass('ant-btn-primary')
    expect(copyButton()).toHaveClass('ant-btn-primary')
    expect(copyButton().compareDocumentPosition(post) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('a broken chat leaves Copy primary', async () => {
    serve((path) => (path === '/telegram/team-chat' ? json(200, { ...CHAT, broken: true }) : undefined))
    renderAt()
    expect(await postButton()).toBeDisabled()
    expect(copyButton()).toHaveClass('ant-btn-primary')
  })

  it('a chat title with markup is literal text in the Posted line; no img element', async () => {
    const MARKUP = '<img src=x onerror=alert(1)>'
    serve((path, { method }) => {
      if (path === '/telegram/team-chat') return json(200, { ...CHAT, chat_title: MARKUP })
      if (path === '/reports/team/telegram' && method === 'POST') {
        return json(200, {
          ...POST_PREVIEW,
          chat_title: MARKUP,
          posted: { posted_at: '2026-11-13T13:05:00Z', posted_by: 'Lead', chat_title: MARKUP },
        })
      }
      return undefined
    })
    renderAt()
    fireEvent.click(await postButton())
    expect(
      await screen.findByText(
        (_, el) => el?.tagName === 'SPAN' && (el.textContent ?? '').startsWith(`Posted to ${MARKUP} at `),
      ),
    ).toBeInTheDocument()
    expect(screen.getAllByText(MARKUP, { selector: 'strong' }).length).toBeGreaterThan(0)
    expect(document.querySelector('img')).toBeNull()
  })

  it('Telegram off: no Post button, Copy primary', async () => {
    serve((path) =>
      path === '/telegram/team-chat' ? json(200, { ...CHAT, enabled: false, bound: false }) : undefined,
    )
    renderAt()
    expect(await screen.findByText('team chat loaded')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Post to team chat/ })).toBeNull()
    expect(copyButton()).toHaveClass('ant-btn-primary')
  })
})
