import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
// The Daily barrel registers the daily cache tags (a save invalidates `team`, 05.4-09).
import '@/entities/Daily'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { TeamPage } from './TeamPage'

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

// AntD measures some components; jsdom has no ResizeObserver.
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

const ticket = (id: number, title: string, over: Record<string, unknown> = {}) => ({
  id,
  key: `UL-${id}`,
  title,
  status: 'IN_PROGRESS',
  priority: 'MEDIUM',
  stuck_days: null,
  ...over,
})

// The person's `wip` (05.4-05): under the team limit unless a test says otherwise.
const NOT_OVER = { count: 0, limit: 1, over: false }
// The person's `daily` (05.4-13): not posted today unless a test says otherwise.
const NOT_POSTED = { posted: false, posted_at: null, on_time: null }

const person = (id: number, name: string, over: Record<string, unknown> = {}) => ({
  id,
  username: name.toLowerCase(),
  name,
  avatar_color: null,
  current: [],
  in_review: [],
  blocked: [],
  last_active_on: null,
  free: false,
  suggested_next: null,
  open_prs: [],
  wip: NOT_OVER,
  daily: NOT_POSTED,
  ...over,
})

// The team status `wip` (05.4-05): the env limits, the review queue below its limit.
const LIMITS = { person: 1, blocked_extra: 1, person_with_blocked: 2, review: 5 }
const teamWip = (review: Partial<{ count: number; full: boolean; over: boolean }> = {}) => ({
  limits: LIMITS,
  review: { count: 3, limit: 5, full: false, over: false, ...review },
})

// Not alphabetical by load: Zoe runs the most, Anna nothing. The UI must keep this order.
const teamStatus = (over: Record<string, unknown> = {}) => ({
  today: '2026-11-12',
  cycle: W46,
  people: [
    person(3, 'Boris', {
      current: [ticket(11, 'Login page')],
      last_active_on: '2026-11-12',
    }),
    person(1, 'Me', {
      in_review: [ticket(12, 'Search API', { status: 'IN_REVIEW' })],
      last_active_on: '2026-11-11',
    }),
    person(7, 'Zoe', {
      current: [ticket(13, 'Board filters'), ticket(14, 'Avatars')],
      blocked: [ticket(15, 'Deploy script', { status: 'BLOCKED' })],
      last_active_on: '2026-11-03',
    }),
    person(2, 'Anna', { free: true }),
  ],
  stuck: [],
  stuck_after_days: 3,
  prs_waiting_review: [],
  cycle_progress: { ...W46, done: 12, total: 30 },
  wip: teamWip(),
  // Today's daily for the team (05.4-13, D-12): 1 of the 3 expected people posted.
  daily: {
    day: '2026-11-12',
    tz: 'Europe/Moscow',
    due_at: '2026-11-12T10:00:00Z',
    posted: 1,
    expected: 3,
  },
  ...over,
})

// Me and Anna are Free, each with a suggestion; only my card may offer Take (U12).
const freeStatus = () =>
  teamStatus({
    people: [
      person(1, 'Me', {
        free: true,
        suggested_next: ticket(31, 'Fix the login page', { status: 'TODO' }),
      }),
      person(2, 'Anna', {
        free: true,
        suggested_next: ticket(32, 'Write the docs', { status: 'TODO' }),
      }),
    ],
  })

// GET /team/settings behind the WIP limits control (05.4-04): the env defaults, nothing stored.
const WIP_DEFAULTS = { person_limit: 1, blocked_extra: 1, review_limit: 5 }
const teamSettings = () => ({
  wip: WIP_DEFAULTS,
  defaults: WIP_DEFAULTS,
  overridden: { person_limit: false, blocked_extra: false, review_limit: false },
  overrides: [],
  revision: 1,
  updated_at: null,
  updated_by: null,
  history: [],
})

const teamGets = () => requests.filter((r) => r.method === 'GET' && r.path === '/team/status').length

type Handler = (path: string, method: string) => Response | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string }[] = []

const serve = (handler: Handler = () => undefined) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method: req.method, path })
    const res = handler(path, req.method)
    if (res) return res
    if (path === '/team/status') return json(200, teamStatus())
    if (path === '/specs/progress') return json(200, { items: [] })
    if (path === '/team/settings') return json(200, teamSettings())
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const renderPage = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'me',
      name: 'Me',
      role: 'member',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/team']}>
        <App>
          <Routes>
            <Route path={RoutePaths.team} element={<TeamPage />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

/** The person card that holds `@username`. */
const cardOf = (username: string) => {
  const handle = screen.getByText(`@${username}`)
  const card = handle.closest('.ant-card')
  if (!card) throw new Error(`no card for ${username}`)
  return card as HTMLElement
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
})

describe('TeamPage', () => {
  it('titles the page Team with the cycle key and range', async () => {
    serve()
    renderPage()
    const heading = await screen.findByRole('heading', { name: 'Team' })
    // The meta sits next to the title; the This week card repeats the week on its first line.
    await waitFor(() =>
      expect(within(heading.parentElement as HTMLElement).getByText('2026-W46 · Nov 9–13')).toBeInTheDocument(),
    )
  })

  it('ends the title row with the team daily count, a link to /daily (D-12, D-13)', async () => {
    serve()
    renderPage()
    // The icon is aria-hidden (UI-SPEC §12), so the link's name is the words alone.
    const link = await screen.findByRole('link', { name: 'Daily: 1 of 3 posted' })
    expect(link).toHaveAttribute('href', '/daily')
    const heading = screen.getByRole('heading', { name: 'Team' })
    const row = heading.parentElement as HTMLElement
    expect(row).toContainElement(link)
    const cycle = within(row).getByText('2026-W46 · Nov 9–13')
    expect(cycle.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(link.querySelector('.anticon-carry-out')).not.toBeNull()
  })

  it('shows no daily link for a team status without the daily block', async () => {
    serve((path) => {
      if (path !== '/team/status') return undefined
      const { daily: _daily, ...old } = teamStatus()
      void _daily
      return json(200, old)
    })
    renderPage()
    await screen.findByText('@boris')
    expect(screen.queryByText(/Daily: /)).not.toBeInTheDocument()
  })

  it("puts each person's daily line on their card, from the team daily block", async () => {
    serve((path) => {
      if (path !== '/team/status') return undefined
      const base = teamStatus()
      return json(200, {
        ...base,
        // Thursday 10:42 Moscow; the due time is far ahead so nothing turns warning.
        daily: { ...base.daily, due_at: '2999-01-01T10:00:00Z' },
        people: base.people.map((p) =>
          p.id === 3
            ? { ...p, daily: { posted: true, posted_at: '2026-11-12T07:42:00Z', on_time: true } }
            : p,
        ),
      })
    })
    renderPage()
    await screen.findByText('@boris')
    const boris = within(cardOf('boris')).getByRole('link', { name: 'posted 10:42' })
    expect(boris).toHaveAttribute('href', '/daily#daily-3')
    expect(within(cardOf('me')).getByText(/not posted yet/)).toBeInTheDocument()
    expect(screen.getAllByText(/not posted yet/)).toHaveLength(3)
  })

  it('refetches the team after a daily save, so the count and the cards update', async () => {
    let posted = 1
    serve((path, method) => {
      if (path === '/team/status') return json(200, teamStatus({ daily: { ...teamStatus().daily, posted } }))
      if (method === 'PUT' && path === '/daily/me') return json(200, { id: 1 })
      return undefined
    })
    const store = renderPage()
    await screen.findByRole('link', { name: /Daily: 1 of 3 posted/ })
    expect(teamGets()).toBe(1)
    posted = 2
    await store.dispatch(
      trackerApi.endpoints.putMyDaily.initiate({
        dailyPut: { progress: 'Did UL-1', blocker: '', help: '', revision: null },
      }),
    )
    await waitFor(() => expect(teamGets()).toBe(2))
    expect(await screen.findByRole('link', { name: /Daily: 2 of 3 posted/ })).toBeInTheDocument()
  })

  it('shows the WIP limits line under the title, before the week progress', async () => {
    serve()
    renderPage()
    const line = await screen.findByText(
      'WIP limits: 1 per person (+1 when blocked) · review queue 5',
    )
    const title = screen.getByRole('heading', { name: 'Team' })
    const week = screen.getByText('This week')
    expect(title.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(line.compareDocumentPosition(week) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("renders people in the server's order, not by name or load", async () => {
    serve()
    renderPage()
    await screen.findByText('@boris')
    const handles = screen.getAllByText(/^@/).map((el) => el.textContent)
    expect(handles).toEqual(['@boris', '@me', '@zoe', '@anna'])
  })

  it('marks my own card with You, and only mine', async () => {
    serve()
    renderPage()
    await screen.findByText('@me')
    expect(within(cardOf('me')).getByText('You')).toBeInTheDocument()
    expect(screen.getAllByText('You')).toHaveLength(1)
  })

  it('shows the day each person was last active, from the server days', async () => {
    serve()
    renderPage()
    await screen.findByText('@boris')
    expect(within(cardOf('boris')).getByText('Active today')).toBeInTheDocument()
    expect(within(cardOf('me')).getByText('Active yesterday')).toBeInTheDocument()
    expect(within(cardOf('zoe')).getByText('Last active Tue, Nov 3')).toBeInTheDocument()
    expect(within(cardOf('anna')).getByText('No activity yet')).toBeInTheDocument()
  })

  it('shows only the non-empty groups, with plain labels and no counts', async () => {
    serve()
    renderPage()
    await screen.findByText('@zoe')
    const zoe = within(cardOf('zoe'))
    expect(zoe.getByText('In progress')).toBeInTheDocument()
    expect(zoe.getByText('Blocked')).toBeInTheDocument()
    expect(zoe.queryByText('In review')).not.toBeInTheDocument()
    expect(zoe.getByRole('link', { name: 'Board filters' })).toHaveAttribute('href', '/tickets/UL-13')
    expect(zoe.getByRole('link', { name: 'Board filters' })).toHaveAttribute('title', 'Board filters')

    const anna = within(cardOf('anna'))
    expect(anna.queryByText('In progress')).not.toBeInTheDocument()
    expect(anna.queryByText('In review')).not.toBeInTheDocument()
    expect(anna.queryByText('Blocked')).not.toBeInTheDocument()

    // Neither the group labels nor anything else carry a number: Zoe runs 2 and has 1 blocked.
    for (const label of ['In progress', 'Blocked']) {
      expect(zoe.getByText(label).textContent).toBe(label)
    }
    const text = cardOf('zoe').textContent ?? ''
    expect(text.replace(/UL-\d+/g, '').replace(/Nov 3/, '')).not.toMatch(/\d/)
  })

  it('shows no PR group on a card without open PRs and the empty Waiting for review card', async () => {
    serve()
    renderPage()
    await screen.findByText('@boris')
    expect(screen.queryByText('Open PRs')).not.toBeInTheDocument()
    expect(screen.getByText('No pull requests are waiting for review.')).toBeInTheDocument()
  })

  it('lists the waiting PRs under Stuck and never counts PRs per person', async () => {
    const pr = (number: number, title: string, waiting_days: number | null) => ({
      repo: 'ulbi-project-group-12/project-tracker',
      repo_name: 'project-tracker',
      number,
      title,
      url: `https://github.com/ulbi-project-group-12/project-tracker/pull/${number}`,
      state: 'open',
      review_state: 'review_required',
      ci_state: 'none',
      head_ref: `feat/UL-${number}-x`,
      ticket_keys: [`UL-${number}`],
      author: { login: 'boris-dev', name: 'Boris', user_id: 3 },
      waiting_days,
      requested_on: null,
      updated_at: '2026-11-12T10:00:00Z',
    })
    serve((path) =>
      path === '/team/status'
        ? json(
            200,
            teamStatus({
              people: [
                person(3, 'Boris', {
                  current: [ticket(11, 'Login page')],
                  open_prs: [pr(11, 'Login page PR', null), pr(16, 'Second PR', null)],
                }),
              ],
              prs_waiting_review: [pr(11, 'Login page PR', 4)],
            }),
          )
        : undefined,
    )
    renderPage()
    expect(await screen.findByText('Waiting 4 days')).toBeInTheDocument()
    const order = ['Stuck', 'Waiting for review', 'Specs'].map((t) => screen.getByText(t))
    for (let i = 1; i < order.length; i++) {
      expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    }
    // The card lists the PRs; nothing next to the person says how many.
    expect(within(cardOf('boris')).getByText('Open PRs')).toBeInTheDocument()
    expect(document.body.textContent).not.toMatch(/\b2 (open )?PRs?\b|PRs merged|review time/i)
  })

  it('shows "Couldn\'t load the team." with Reload team when the status call fails', async () => {
    serve((path) => (path === '/team/status' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load the team.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload team' })).toBeInTheDocument()
  })

  it("keeps the people when the limits can't load", async () => {
    serve((path) => (path === '/team/settings' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load the WIP limits.")).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload limits' })).toBeInTheDocument()
    expect(await screen.findByText('@boris')).toBeInTheDocument()
  })

  it('keeps the limits line when the team status fails', async () => {
    serve((path) => (path === '/team/status' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load the team.")).toBeInTheDocument()
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5'),
    ).toBeInTheDocument()
  })

  it('offers Take only on my own Free card', async () => {
    serve((path) => (path === '/team/status' ? json(200, freeStatus()) : undefined))
    renderPage()
    await screen.findByText('@me')
    expect(
      within(cardOf('me')).getByRole('button', { name: 'Take UL-31: Fix the login page' }),
    ).toBeInTheDocument()
    expect(within(cardOf('anna')).getByRole('link', { name: 'Write the docs' })).toBeInTheDocument()
    expect(within(cardOf('anna')).queryByRole('button')).not.toBeInTheDocument()
  })

  it('takes the suggestion from my card, says it is mine and refetches the team', async () => {
    serve((path, method) => {
      if (path === '/team/status') return json(200, freeStatus())
      if (method === 'POST' && path === '/tickets/UL-31/take') {
        return json(200, { id: 31, key: 'UL-31', assignees: [1] })
      }
      return undefined
    })
    renderPage()
    const take = await screen.findByRole('button', { name: 'Take UL-31: Fix the login page' })
    expect(teamGets()).toBe(1)
    fireEvent.click(take)
    expect(await screen.findByText('UL-31 is yours.')).toBeInTheDocument()
    expect(requests.some((r) => r.method === 'POST' && r.path === '/tickets/UL-31/take')).toBe(true)
    await waitFor(() => expect(teamGets()).toBeGreaterThanOrEqual(2))
  })

  it('explains already_taken and refetches the team', async () => {
    serve((path, method) => {
      if (path === '/team/status') return json(200, freeStatus())
      if (method === 'POST' && path === '/tickets/UL-31/take') {
        return json(409, { detail: 'taken', code: 'already_taken' })
      }
      return undefined
    })
    renderPage()
    fireEvent.click(await screen.findByRole('button', { name: 'Take UL-31: Fix the login page' }))
    expect(
      await screen.findByText('Someone else already took this ticket. Pick another one.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(teamGets()).toBeGreaterThanOrEqual(2))
  })

  it('keeps the people when the spec call fails, and says so in the Specs card', async () => {
    serve((path) => (path === '/specs/progress' ? json(500, { detail: 'boom' }) : undefined))
    renderPage()
    expect(await screen.findByText("Couldn't load spec progress.")).toBeInTheDocument()
    expect(screen.getByText('@boris')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reload specs' })).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load the team.")).not.toBeInTheDocument()
  })

  it('shows the week progress above the people, then Stuck and Specs', async () => {
    serve((path) =>
      path === '/specs/progress'
        ? json(200, { items: [{ label: 'spec:login', closed: 3, total: 7 }] })
        : undefined,
    )
    renderPage()
    expect(await screen.findByLabelText('This week: 12 of 30 tickets done')).toBeInTheDocument()
    expect(screen.getByText('12 of 30 tickets done')).toBeInTheDocument()
    expect(await screen.findByText('3 / 7 closed')).toBeInTheDocument()
    const order = ['This week', '@boris', 'Stuck', 'Specs'].map((t) => screen.getByText(t))
    for (let i = 1; i < order.length; i++) {
      expect(order[i - 1].compareDocumentPosition(order[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    }
  })

  it('shows skeletons in the cards on first load', () => {
    fetchMock.mockReturnValue(new Promise(() => {}))
    renderPage()
    expect(document.querySelectorAll('.ant-skeleton').length).toBeGreaterThanOrEqual(4)
    expect(screen.getByText('This week')).toBeInTheDocument()
    expect(screen.getByText('Stuck')).toBeInTheDocument()
    expect(screen.getByText('Waiting for review')).toBeInTheDocument()
    expect(screen.getByText('Specs')).toBeInTheDocument()
  })
})

// UI2-WR-01: Interaction Contract 4 relies on refetch-on-focus (no polling); teammates mostly
// change tickets over MCP, so a tab left open must catch up when the member comes back to it.
describe('TeamPage: refetch on focus', () => {
  const specGets = () =>
    requests.filter((r) => r.method === 'GET' && r.path === '/specs/progress').length

  it('refetches the team status and spec progress when the window regains focus or goes online', async () => {
    serve()
    const store = renderPage()
    expect(await screen.findByText('@boris')).toBeInTheDocument()
    await waitFor(() => expect(specGets()).toBe(1))
    expect(teamGets()).toBe(1)

    store.dispatch(rtkApi.internalActions.onFocus())
    await waitFor(() => expect(teamGets()).toBe(2))
    await waitFor(() => expect(specGets()).toBe(2))

    store.dispatch(rtkApi.internalActions.onOnline())
    await waitFor(() => expect(teamGets()).toBe(3))
  })
})

describe('TeamPage: review queue banner (D-07, UI-SPEC §4)', () => {
  it('sits between the title row and the WIP limits line when the queue is full', async () => {
    serve((path) =>
      path === '/team/status'
        ? json(200, teamStatus({ wip: teamWip({ count: 5, full: true }) }))
        : undefined,
    )
    renderPage()
    const banner = await screen.findByText('Review queue is full (5/5). Review first.')
    const alert = banner.closest('.ant-alert') as HTMLElement
    expect(alert).toHaveClass('ant-alert-warning')
    expect(within(alert).getByRole('link', { name: 'Open review queue' })).toHaveAttribute(
      'href',
      '/active?status=IN_REVIEW',
    )
    const line = await screen.findByText(
      'WIP limits: 1 per person (+1 when blocked) · review queue 5',
    )
    const title = screen.getByRole('heading', { name: 'Team' })
    expect(title.compareDocumentPosition(alert) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(alert.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('says over its limit past it', async () => {
    serve((path) =>
      path === '/team/status'
        ? json(200, teamStatus({ wip: teamWip({ count: 7, full: true, over: true }) }))
        : undefined,
    )
    renderPage()
    expect(
      await screen.findByText('Review queue is over its limit (7/5). Review first.'),
    ).toBeInTheDocument()
  })

  it('shows no banner while the queue is below its limit', async () => {
    serve()
    renderPage()
    await screen.findByText('@boris')
    expect(screen.queryByText(/Review queue is/)).not.toBeInTheDocument()
  })

  it('keeps Take enabled on my card while the queue is over (soft, D-07)', async () => {
    serve((path) =>
      path === '/team/status'
        ? json(200, { ...freeStatus(), wip: teamWip({ count: 6, full: true, over: true }) })
        : undefined,
    )
    renderPage()
    await screen.findByText('Review queue is over its limit (6/5). Review first.')
    expect(
      within(cardOf('me')).getByRole('button', { name: 'Take UL-31: Fix the login page' }),
    ).toBeEnabled()
  })
})

describe('TeamPage: Over WIP and limit N on the person cards (D-07, D-01c)', () => {
  const overStatus = () =>
    teamStatus({
      people: [
        person(3, 'Boris', { current: [ticket(11, 'Login page')], wip: { count: 1, limit: 1, over: false } }),
        person(7, 'Zoe', {
          current: [ticket(13, 'Board filters'), ticket(14, 'Avatars')],
          wip: { count: 3, limit: 2, over: true },
        }),
        person(2, 'Anna', { free: true }),
      ],
    })
  const zoeOverride = () => ({
    ...teamSettings(),
    overrides: [
      {
        user_id: 7,
        name: 'Zoe',
        person_limit: 2,
        updated_at: '2026-11-08T11:02:00Z',
        updated_by: { id: 1, name: 'Andrew' },
      },
    ],
  })

  it("marks who is over WIP and who has a personal limit, from team status and the settings", async () => {
    serve((path) => {
      if (path === '/team/status') return json(200, overStatus())
      if (path === '/team/settings') return json(200, zoeOverride())
      return undefined
    })
    renderPage()
    await screen.findByText('@zoe')
    const zoe = cardOf('zoe')
    expect(within(zoe).getByText('Over WIP · 3/2')).toBeInTheDocument()
    expect(
      await within(zoe).findByRole('img', {
        name: 'A lead set a personal WIP limit of 2 (team limit 1).',
      }),
    ).toHaveTextContent('limit 2')
    for (const name of ['boris', 'anna']) {
      expect(within(cardOf(name)).queryByText(/Over WIP/)).not.toBeInTheDocument()
      expect(within(cardOf(name)).queryByText(/^limit /)).not.toBeInTheDocument()
    }
    // One settings request for the control and the markers (RTK dedupes the cache entry).
    expect(requests.filter((r) => r.path === '/team/settings')).toHaveLength(1)
  })

  it('renders the cards without any limit marker when the settings fail', async () => {
    serve((path) => {
      if (path === '/team/status') return json(200, overStatus())
      if (path === '/team/settings') return json(500, { detail: 'boom', code: 'internal' })
      return undefined
    })
    renderPage()
    await screen.findByText('@zoe')
    expect(within(cardOf('zoe')).getByText('Over WIP · 3/2')).toBeInTheDocument()
    await waitFor(() =>
      expect(requests.some((r) => r.path === '/team/settings')).toBe(true),
    )
    expect(screen.queryByText(/^limit \d/)).not.toBeInTheDocument()
  })
})
