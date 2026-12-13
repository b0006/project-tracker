import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { ReportPage } from './ReportPage'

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

// AntD's Select, TextArea autoSize and Typography measure themselves; jsdom has no ResizeObserver.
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

const HINT =
  'Опишите своими словами, что мешало или может помешать. Если сложностей нет — напишите «Нет».'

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
const closedCycle = (week: number, first: string, last: string) => ({
  ...CYCLE_W46,
  id: week,
  key: `2026-W${week}`,
  iso_week: week,
  status: 'closed',
  first_day: first,
  last_day: last,
  is_current: false,
})

const W45 = { key: '2026-W45', first_day: '2026-11-02', last_day: '2026-11-06' }
const W44 = { key: '2026-W44', first_day: '2026-10-26', last_day: '2026-10-30' }

const report = (over: Record<string, unknown> = {}) => ({
  id: 7,
  cycle: W46,
  week: 'current',
  editable: true,
  status: 'draft',
  done: '- UL-3 Login page',
  planned: '- UL-5 Signup form',
  problems: '',
  revision: 1,
  problems_hint: HINT,
  blocked_hints: [],
  github_hints: [],
  generated_at: '2026-11-13T10:00:00Z',
  updated_at: '2026-11-13T10:00:00Z',
  submitted_at: null,
  latest_submission: null,
  ...over,
})

const RENDERED = 'Лена\nЧто сделано:\n- UL-3 Login page\nЧто планируем:\n- UL-5 Signup form\nСложности:\nНет'

type Handler = (
  path: string,
  init: { method: string; body: Record<string, unknown> | undefined; search: string },
) => Response | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; search: string; body: unknown }[] = []

const serve = (handler: Handler) => {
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
    if (path === '/reports/me') return json(200, report())
    if (path === '/cycles') return json(200, { items: [] })
    if (path === '/cycles/current') {
      return json(200, { cycle: CYCLE_W46, tickets: [], counts: { tickets: 0, done: 0, unassigned: 0 } })
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const puts = () => requests.filter((r) => r.method === 'PUT' && r.path === '/reports/7')
const submits = () => requests.filter((r) => r.method === 'POST' && r.path === '/reports/7/submit')

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path = '/report', role: 'lead' | 'member' = 'member') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 2,
      username: 'lena',
      name: 'Lena',
      role,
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
            <Route path={RoutePaths.report} element={<ReportPage />} />
            <Route path={RoutePaths.teamReport} element={<div>Team report page</div>} />
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

const selectedSegment = () =>
  document.querySelector('.ant-segmented-item-selected')?.textContent ?? null
const location = () => screen.getByTestId('location').textContent

const section = (name: string) => screen.getByRole('textbox', { name }) as HTMLTextAreaElement

// jsdom never ends AntD's leave animation, so a closed modal stays in the DOM with `-leave`.
const openDialogs = () =>
  screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('ReportPage: this week', () => {
  it('opens this week (GET /reports/me?cycle=current) with the server text and an empty «Сложности»', async () => {
    serve(() => undefined)
    renderAt()

    expect(await screen.findByRole('heading', { name: 'My report' })).toBeInTheDocument()
    expect(await screen.findByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    const gets = requests.filter((r) => r.path === '/reports/me')
    expect(gets[0].search).toBe('?cycle=current')

    for (const name of ['Что сделано', 'Что планируем', 'Сложности']) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(section('Что сделано').value).toBe('- UL-3 Login page')
    expect(section('Что планируем').value).toBe('- UL-5 Signup form')
    const problems = section('Сложности')
    expect(problems.value).toBe('')
    expect(problems).not.toHaveAttribute('placeholder')
    // The server's hint is the helper line, never text inside the section (D-04).
    expect(screen.getByText(HINT)).toBeInTheDocument()
    expect(problems).toHaveAccessibleDescription(HINT)
  })

  it('shows the Russian format placeholders in empty sections and no filler text', async () => {
    serve((path) => (path === '/reports/me' ? json(200, report({ done: '', planned: '' })) : undefined))
    renderAt()

    expect(await screen.findByRole('textbox', { name: 'Что сделано' })).toHaveAttribute(
      'placeholder',
      '- UL-12 Что сделали',
    )
    expect(section('Что сделано').value).toBe('')
    expect(section('Что планируем')).toHaveAttribute('placeholder', '- UL-15 Что дальше')
  })

  it('autosaves once after 1500 ms with the revision, then uses the revision the save returned', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout'] })
    let revision = 1
    serve((path, { method, body }) => {
      if (method === 'PUT' && path === '/reports/7') {
        revision += 1
        return json(200, report({ ...body, revision, updated_at: '2026-11-13T13:20:00Z' }))
      }
      return undefined
    })
    renderAt()

    const done = await screen.findByRole('textbox', { name: 'Что сделано' })
    fireEvent.change(done, { target: { value: '- UL-3 Login page\n- UL-4 Logout' } })
    fireEvent.change(done, { target: { value: '- UL-3 Login page\n- UL-4 Logout button' } })
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(puts()).toHaveLength(0)

    await act(() => vi.advanceTimersByTimeAsync(600))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).toEqual({
      done: '- UL-3 Login page\n- UL-4 Logout button',
      planned: '- UL-5 Signup form',
      problems: '',
      revision: 1,
    })
    expect(await screen.findByText(/^Saved/)).toBeInTheDocument()

    fireEvent.change(section('Сложности'), { target: { value: 'Нет' } })
    await act(() => vi.advanceTimersByTimeAsync(1600))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ problems: 'Нет', revision: 2 })
  })

  it('submits through the preview: confirm false shows the block, the modal sends confirm true', async () => {
    serve((path, { method, body }) => {
      if (method === 'PUT' && path === '/reports/7') {
        return json(200, report({ ...body, revision: 2 }))
      }
      if (method === 'POST' && path === '/reports/7/submit') {
        return body?.confirm
          ? json(200, {
              applied: true,
              rendered_text: RENDERED,
              ticket_refs: [],
              version: 1,
              revision: 3,
              submitted_at: '2026-11-13T13:25:00Z',
            })
          : json(200, {
              applied: false,
              rendered_text: RENDERED,
              ticket_refs: [],
              version: null,
              revision: 2,
              submitted_at: null,
            })
      }
      return undefined
    })
    renderAt()

    fireEvent.change(await screen.findByRole('textbox', { name: 'Сложности' }), {
      target: { value: 'Нет' },
    })
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))

    const dialog = await screen.findByRole('dialog')
    // The pending edit was saved first, then the preview went out with the new revision.
    expect(puts()).toHaveLength(1)
    expect(submits()[0].body).toEqual({
      done: '- UL-3 Login page',
      planned: '- UL-5 Signup form',
      problems: 'Нет',
      revision: 2,
      confirm: false,
    })
    expect(screen.getByText('Submit your report for 2026-W46?')).toBeInTheDocument()
    expect(
      screen.getByText('This is exactly what your lead copies into «Еженедельные отчёты».'),
    ).toBeInTheDocument()
    // The server's rendered_text, byte for byte, as plain text.
    const blocks = Array.from(dialog.querySelectorAll('.ant-typography'))
    expect(blocks.some((el) => el.textContent === RENDERED)).toBe(true)

    const ok = screen
      .getAllByRole('button', { name: 'Submit report' })
      .find((b) => dialog.contains(b))!
    fireEvent.click(ok)

    expect(await screen.findByText('Report submitted for 2026-W46.')).toBeInTheDocument()
    expect(submits()).toHaveLength(2)
    expect(submits()[1].body).toMatchObject({ problems: 'Нет', revision: 2, confirm: true })
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    // An applied submit refetches the report; the primary now reads Submit again.
    await waitFor(() =>
      expect(requests.filter((r) => r.path === '/reports/me').length).toBeGreaterThan(1),
    )
    expect(screen.getByRole('button', { name: /Submit again/ })).toBeInTheDocument()
    // The title row's tag follows the editor's copy of the report, not the refetch.
    expect(screen.getByText('Submitted').closest('.ant-tag')).toHaveClass('ant-tag-success')
  })
})

describe('ReportPage: last week, older weeks and the week link', () => {
  it('?cycle=previous selects Last week, says it is still editable and shows the editor', async () => {
    serve((path, { search }) =>
      path === '/reports/me' && search === '?cycle=previous'
        ? json(200, report({ id: 8, cycle: W45, week: 'previous', done: '- UL-2 Old' }))
        : undefined,
    )
    renderAt('/report?cycle=previous')

    expect(await screen.findByText('2026-W45 · Nov 2–6')).toBeInTheDocument()
    expect(selectedSegment()).toBe('Last week')
    expect(
      screen.getByText(
        "This is last week's report. You can still edit and submit it until this week ends.",
      ),
    ).toBeInTheDocument()
    expect(section('Что сделано').value).toBe('- UL-2 Old')
  })

  it('?cycle=<this week key> renders the This week view', async () => {
    serve(() => undefined)
    renderAt('/report?cycle=2026-w46')
    expect(await screen.findByRole('textbox', { name: 'Что сделано' })).toBeInTheDocument()
    expect(requests.find((r) => r.path === '/reports/me')?.search).toBe('?cycle=2026-W46')
    expect(selectedSegment()).toBe('This week')
    expect(screen.queryByText(/This is last week's report/)).not.toBeInTheDocument()
  })

  it('an older week is read-only: the latest submission, its version, no textarea or button', async () => {
    serve((path) =>
      path === '/reports/me'
        ? json(
            200,
            report({
              id: 3,
              cycle: W44,
              week: 'past',
              editable: false,
              status: 'submitted',
              blocked_hints: [],
              github_hints: [],
              latest_submission: {
                version: 2,
                submitted_at: '2026-10-30T13:20:00Z',
                done: '- UL-1 Shipped',
                planned: '- UL-2 Next',
                problems: 'Нет',
                rendered_text: 'x',
              },
            }),
          )
        : undefined,
    )
    renderAt('/report?cycle=2026-W44')

    expect(
      await screen.findByText(
        "Reports for 2026-W44 are read-only. You can change this week's and last week's reports.",
      ),
    ).toBeInTheDocument()
    for (const name of ['Что сделано', 'Что планируем', 'Сложности']) {
      expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    }
    expect(screen.getByText('- UL-1 Shipped')).toBeInTheDocument()
    expect(screen.getByText(/^Submitted .+ · version 2$/)).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Submit|Regenerate/ })).not.toBeInTheDocument()
    expect(selectedSegment()).toBeNull()
    // Only the read view was called: nothing was saved, regenerated or submitted.
    expect(requests.filter((r) => r.method !== 'GET')).toHaveLength(0)
  })

  it('an older week that was never submitted says so', async () => {
    serve((path) =>
      path === '/reports/me'
        ? json(200, report({ id: null, cycle: W44, week: 'past', editable: false, status: 'not_started', revision: 0 }))
        : undefined,
    )
    renderAt('/report?cycle=2026-W44')
    expect(await screen.findByText("You didn't submit a report for 2026-W44.")).toBeInTheDocument()
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  })

  it('a missing last week (404) shows "No report for last week."', async () => {
    serve((path) =>
      path === '/reports/me'
        ? json(404, { detail: 'There was no cycle last week.', code: 'not_found' })
        : undefined,
    )
    renderAt('/report?cycle=previous')
    expect(await screen.findByText('No report for last week.')).toBeInTheDocument()
    expect(screen.queryByText('There was no cycle last week.')).not.toBeInTheDocument()
  })

  it('a failed load offers Reload report', async () => {
    serve((path) => (path === '/reports/me' ? json(500, { detail: 'boom' }) : undefined))
    renderAt()
    expect(await screen.findByText("Couldn't load your report.")).toBeInTheDocument()
    serve(() => undefined)
    fireEvent.click(screen.getByRole('button', { name: 'Reload report' }))
    expect(await screen.findByRole('textbox', { name: 'Что сделано' })).toBeInTheDocument()
  })

  it.each(['sprint', 'next'])('?cycle=%s is invalid: a warning, no request with it, Show this week', async (bad) => {
    serve(() => undefined)
    renderAt(`/report?cycle=${bad}`)

    expect(
      await screen.findByText("That week isn't valid. Cycle keys look like 2026-W46."),
    ).toBeInTheDocument()
    expect(requests.some((r) => (r.path + r.search).includes(bad))).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: 'Show this week' }))
    await waitFor(() => expect(location()).toBe('/report'))
    expect(await screen.findByRole('textbox', { name: 'Что сделано' })).toBeInTheDocument()
    expect(requests.some((r) => (r.path + r.search).includes(bad))).toBe(false)
  })

  it('Past weeks lists older closed weeks and opens one read-only', async () => {
    serve((path, { search }) => {
      if (path === '/cycles') {
        return json(200, {
          items: [
            closedCycle(45, '2026-11-02', '2026-11-06'),
            closedCycle(44, '2026-10-26', '2026-10-30'),
          ],
        })
      }
      if (path === '/reports/me' && search === '?cycle=2026-W44') {
        return json(200, report({ id: 3, cycle: W44, week: 'past', editable: false, status: 'not_started' }))
      }
      return undefined
    })
    renderAt()
    await screen.findByRole('textbox', { name: 'Что сделано' })

    fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Past weeks' }))
    const option = await screen.findByText('2026-W44 · Oct 26–30')
    expect(screen.queryByText('2026-W45 · Nov 2–6')).not.toBeInTheDocument()
    fireEvent.click(option)
    await waitFor(() => expect(location()).toBe('/report?cycle=2026-W44'))
    expect(await screen.findByText("You didn't submit a report for 2026-W44.")).toBeInTheDocument()
  })

  it('switching weeks saves the pending edit first', async () => {
    serve((path, { method, body, search }) => {
      if (method === 'PUT') return json(200, report({ ...body, revision: 2 }))
      if (path === '/reports/me' && search === '?cycle=previous') {
        return json(200, report({ id: 8, cycle: W45, week: 'previous' }))
      }
      return undefined
    })
    renderAt()
    fireEvent.change(await screen.findByRole('textbox', { name: 'Что сделано' }), {
      target: { value: 'typed just now' },
    })
    fireEvent.click(screen.getByText('Last week'))

    await waitFor(() => expect(location()).toBe('/report?cycle=previous'))
    const put = requests.findIndex((r) => r.method === 'PUT')
    const previous = requests.findIndex((r) => r.search === '?cycle=previous')
    expect(put).toBeGreaterThanOrEqual(0)
    expect(put).toBeLessThan(previous)
    expect(requests[put].body).toMatchObject({ done: 'typed just now', revision: 1 })
  })

  // UI1-WR-02: a failed flush (or a paused autosave) never drops the text without asking.
  it('switching weeks with a failed save asks first: Stay here keeps the text, Switch anyway leaves', async () => {
    serve((path, { method, search }) => {
      if (method === 'PUT') throw new TypeError('Failed to fetch')
      if (path === '/reports/me' && search === '?cycle=previous') {
        return json(200, report({ id: 8, cycle: W45, week: 'previous' }))
      }
      return undefined
    })
    renderAt()
    fireEvent.change(await screen.findByRole('textbox', { name: 'Что сделано' }), {
      target: { value: 'unsaved words' },
    })
    fireEvent.click(screen.getByText('Last week'))

    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const dialog = openDialogs()[0]
    expect(dialog).toHaveTextContent("Your latest changes aren't saved")
    expect(dialog).toHaveTextContent('Copy your text first if you need it. Switch weeks anyway?')
    expect(location()).toBe('/report')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Stay here' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(location()).toBe('/report')
    expect(section('Что сделано').value).toBe('unsaved words')
    expect(selectedSegment()).toBe('This week')

    fireEvent.click(screen.getByText('Last week'))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const leave = within(openDialogs()[0]).getByRole('button', { name: 'Switch anyway' })
    expect(leave).toHaveClass('ant-btn-dangerous')
    fireEvent.click(leave)
    await waitFor(() => expect(location()).toBe('/report?cycle=previous'))
  })

  it('switching weeks while autosave is paused by a conflict asks first too', async () => {
    serve((path, { method, search }) => {
      if (method === 'PUT') return json(409, { detail: 'x', code: 'stale_draft' })
      if (path === '/reports/me' && search === '?cycle=previous') {
        return json(200, report({ id: 8, cycle: W45, week: 'previous' }))
      }
      return undefined
    })
    renderAt()
    fireEvent.change(await screen.findByRole('textbox', { name: 'Что сделано' }), {
      target: { value: 'mine' },
    })
    fireEvent.blur(section('Что сделано'))
    expect(await screen.findByRole('button', { name: 'Reload draft' })).toBeInTheDocument()
    fireEvent.click(screen.getByText('Last week'))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    expect(location()).toBe('/report')
  })

  it('switching weeks with nothing unsaved asks nothing', async () => {
    serve((path, { search }) =>
      path === '/reports/me' && search === '?cycle=previous'
        ? json(200, report({ id: 8, cycle: W45, week: 'previous' }))
        : undefined,
    )
    renderAt()
    await screen.findByRole('textbox', { name: 'Что сделано' })
    fireEvent.click(screen.getByText('Last week'))
    await waitFor(() => expect(location()).toBe('/report?cycle=previous'))
    expect(openDialogs()).toHaveLength(0)
  })

  // UI1-CR-01: the week toggle (or leaving and coming back) must not remount the editor from the
  // first cached copy, with the text from before the edits and an old revision.
  it('coming back to this week shows the saved text and carries the saved revision', async () => {
    // A server that keeps what was saved.
    let held = report()
    serve((path, { method, body, search }) => {
      if (method === 'PUT' && path === '/reports/7') {
        if (body!.revision !== held.revision) return json(409, { detail: 'x', code: 'stale_draft' })
        held = report({ ...body, revision: held.revision + 1 })
        return json(200, held)
      }
      if (path === '/reports/me' && search === '?cycle=previous') {
        return json(200, report({ id: 8, cycle: W45, week: 'previous' }))
      }
      if (path === '/reports/me') return json(200, held)
      return undefined
    })
    renderAt()
    fireEvent.change(await screen.findByRole('textbox', { name: 'Что сделано' }), {
      target: { value: 'my edit' },
    })
    fireEvent.blur(section('Что сделано'))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(await screen.findByText(/^Saved/)).toBeInTheDocument()

    fireEvent.click(screen.getByText('Last week'))
    await waitFor(() => expect(location()).toBe('/report?cycle=previous'))
    expect(await screen.findByText('2026-W45 · Nov 2–6')).toBeInTheDocument()
    fireEvent.click(screen.getByText('This week'))
    await waitFor(() => expect(location()).toBe('/report'))

    await waitFor(() => expect(section('Что сделано').value).toBe('my edit'))
    fireEvent.change(section('Сложности'), { target: { value: 'Нет' } })
    fireEvent.blur(section('Сложности'))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: 'my edit', problems: 'Нет', revision: 2 })
    await waitFor(() => expect(screen.getAllByText(/^Saved/).length).toBeGreaterThan(0))
    expect(screen.queryByText(/This draft changed somewhere else/)).not.toBeInTheDocument()
  })
})

describe('ReportPage: the lead link to the team report', () => {
  it('a lead sees See the team report with the same cycle param', async () => {
    serve((path) => (path === '/reports/me' ? json(200, report({ week: 'previous', cycle: W45 })) : undefined))
    renderAt('/report?cycle=previous', 'lead')
    const link = await screen.findByRole('button', { name: 'See the team report' })
    fireEvent.click(link)
    await waitFor(() => expect(location()).toBe('/report/team?cycle=previous'))
  })

  it('a member does not see it', async () => {
    serve(() => undefined)
    renderAt()
    expect(await screen.findByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'See the team report' })).toBeNull()
  })

  // R2-WR-01: another writer (an AI client, another tab) moved the draft on while I was on Last
  // week. Coming back must mount the server's copy, not the cached one, or the first keystroke
  // gets a false stale_draft.
  it('coming back mounts the copy another writer saved meanwhile, not the cached one', async () => {
    let held = report()
    serve((path, { search }) => {
      if (path === '/reports/me' && search === '?cycle=previous') {
        return json(200, report({ id: 8, cycle: W45, week: 'previous' }))
      }
      if (path === '/reports/me') return json(200, held)
      return undefined
    })
    renderAt()
    await waitFor(() => expect(section('Что сделано').value).toBe('- UL-3 Login page'))
    fireEvent.click(screen.getByText('Last week'))
    expect(await screen.findByText('2026-W45 · Nov 2–6')).toBeInTheDocument()

    held = report({ done: '- UL-3 Login page (from MCP)', revision: 2 })
    fireEvent.click(screen.getByText('This week'))
    await waitFor(() => expect(location()).toBe('/report'))
    await waitFor(() => expect(section('Что сделано').value).toBe('- UL-3 Login page (from MCP)'))
  })

  // R2-WR-04: a week after this one is 422 invalid_cycle_key, not a connection problem.
  it('a week after this one says reports exist only up to this week and offers Show this week', async () => {
    serve((path) =>
      path === '/reports/me'
        ? json(422, { detail: 'Reports exist only for this week and earlier.', code: 'invalid_cycle_key' })
        : undefined,
    )
    renderAt('/report?cycle=2026-W50')
    expect(
      await screen.findByText('There is no report for that week yet. Reports exist only for this week and earlier.'),
    ).toBeInTheDocument()
    expect(screen.queryByText("Couldn't load your report.")).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Show this week' }))
    await waitFor(() => expect(location()).toBe('/report'))
  })
})
