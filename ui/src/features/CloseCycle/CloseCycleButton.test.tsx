import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Cycle } from '@/entities/Cycle'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CloseCycleButton } from './CloseCycleButton'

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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const W46 = {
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
} as Cycle

const result = (over: Record<string, unknown> = {}) => ({
  cycle: W46,
  applied: false,
  already_closed: false,
  to_carry: 3,
  finished: 5,
  successor_key: '2026-W47',
  summary: null,
  ...over,
})

const fetchMock = vi.fn()
const bodies: unknown[] = []

const serve = (preview: unknown, confirm: () => Response = () => json(200, result({ applied: true }))) =>
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const body = JSON.parse(await req.clone().text())
    bodies.push(body)
    return (body as { confirm: boolean }).confirm ? confirm() : json(200, preview)
  })

const Location = () => {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname}</div>
}

const renderButton = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/cycles/2026-W46']}>
        <App>
          <CloseCycleButton cycle={W46} />
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const lastButton = (name: string) => {
  const all = screen.getAllByRole('button', { name })
  return all[all.length - 1]
}

describe('CloseCycleButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    bodies.length = 0
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('previews with confirm: false, then confirms with confirm: true, toasts and goes to this week', async () => {
    serve(result(), () => json(200, result({ applied: true })))
    renderButton()
    const button = screen.getByRole('button', { name: /Close cycle/ })
    expect(button).toHaveClass('ant-btn-dangerous')
    fireEvent.click(button)

    const dialog = await screen.findByRole('dialog')
    expect(bodies).toEqual([{ confirm: false }])
    expect(within(dialog).getAllByText('Close 2026-W46 now?').length).toBeGreaterThan(0)
    expect(
      within(dialog).getByText(
        "The week isn't over yet. Closing now moves 3 unfinished tickets to 2026-W47, and 2026-W47 becomes this week right away. 5 finished tickets stay in this cycle's history. A closed cycle can't be reopened.",
      ),
    ).toBeInTheDocument()
    const ok = within(dialog).getByRole('button', { name: 'Close cycle' })
    expect(ok).toHaveClass('ant-btn-dangerous')
    fireEvent.click(ok)

    expect(await screen.findByText('2026-W46 is closed. 3 tickets carried over to 2026-W47.')).toBeInTheDocument()
    expect(bodies).toEqual([{ confirm: false }, { confirm: true }])
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent(/^\/cycles$/))
  })

  it('uses the N = 0 copy and the short toast', async () => {
    serve(result({ to_carry: 0, finished: 1 }), () =>
      json(200, result({ applied: true, to_carry: 0, finished: 1 })),
    )
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: /Close cycle/ }))
    const dialog = await screen.findByRole('dialog')
    expect(
      within(dialog).getByText(
        "The week isn't over yet. Nothing is unfinished, so nothing carries over. 1 finished ticket stays in this cycle's history. A closed cycle can't be reopened.",
      ),
    ).toBeInTheDocument()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close cycle' }))
    expect(await screen.findByText('2026-W46 is closed.')).toBeInTheDocument()
  })

  it('Keep it open sends nothing more', async () => {
    serve(result())
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: /Close cycle/ }))
    await screen.findByRole('dialog')
    fireEvent.click(lastButton('Keep it open'))
    await new Promise((r) => setTimeout(r, 30))
    expect(bodies).toEqual([{ confirm: false }])
    expect(screen.getByTestId('location')).toHaveTextContent('/cycles/2026-W46')
  })

  it('an already-closed race shows the same success', async () => {
    serve(result(), () =>
      json(
        200,
        result({
          already_closed: true,
          to_carry: 0,
          successor_key: '2026-W47',
          summary: { carried: 2, carried_to: '2026-W47' },
        }),
      ),
    )
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: /Close cycle/ }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close cycle' }))
    expect(await screen.findByText('2026-W46 is closed. 2 tickets carried over to 2026-W47.')).toBeInTheDocument()
  })

  it('a preview error toasts the mapped copy and opens no confirm', async () => {
    fetchMock.mockImplementation(async () => json(403, { detail: 'no', code: 'forbidden' }))
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: /Close cycle/ }))
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    expect(screen.queryByText('Close 2026-W46 now?')).not.toBeInTheDocument()
  })

  it('a confirm error toasts the mapped copy and stays on the page', async () => {
    serve(result(), () => json(409, { detail: 'x', code: 'cycle_not_active' }))
    renderButton()
    fireEvent.click(screen.getByRole('button', { name: /Close cycle/ }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Close cycle' }))
    expect(await screen.findByText('Only the active cycle can be closed.')).toBeInTheDocument()
    expect(screen.getByTestId('location')).toHaveTextContent('/cycles/2026-W46')
  })
})
