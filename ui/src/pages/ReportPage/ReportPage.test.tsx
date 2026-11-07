import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { RoutePaths } from '@/shared/const/router'
import { ReportPage } from './ReportPage'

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
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const puts = () => requests.filter((r) => r.method === 'PUT' && r.path === '/reports/7')
const submits = () => requests.filter((r) => r.method === 'POST' && r.path === '/reports/7/submit')

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname + loc.search}</div>
}

const renderAt = (path = '/report') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 2,
      username: 'lena',
      name: 'Lena',
      role: 'member',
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
          </Routes>
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return store
}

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
    expect(screen.getByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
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
