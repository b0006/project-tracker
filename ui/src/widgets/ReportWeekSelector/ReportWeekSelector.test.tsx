import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ReportWeekSelector } from './ReportWeekSelector'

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

const day = (d: Date) => d.toISOString().slice(0, 10)

// 2026-W46 starts on Monday, Nov 9; every earlier week is 7 days before.
const cycle = (week: number, status = 'closed') => {
  const monday = new Date(Date.UTC(2026, 10, 9 - 7 * (46 - week)))
  const friday = new Date(monday.getTime() + 4 * 86400000)
  return {
    id: week,
    key: `2026-W${String(week).padStart(2, '0')}`,
    iso_year: 2026,
    iso_week: week,
    status,
    starts_at: monday.toISOString(),
    ends_at: monday.toISOString(),
    first_day: day(monday),
    last_day: day(friday),
    closed_at: null,
    is_current: status === 'active',
    is_next: false,
    summary: null,
  }
}

const fetchMock = vi.fn()

const serve = (closed: unknown[]) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (path === '/cycles/current') return json(200, { cycle: cycle(46, 'active'), tickets: [], counts: { tickets: 0, done: 0, unassigned: 0 } })
    if (path === '/cycles') return json(200, { items: closed })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const renderSelector = (props: Partial<Parameters<typeof ReportWeekSelector>[0]> = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  const onSelect = vi.fn()
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <ReportWeekSelector week="current" cycleKey="2026-W46" onSelect={onSelect} {...props} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return onSelect
}

const openPastWeeks = () => fireEvent.mouseDown(screen.getByRole('combobox', { name: 'Past weeks' }))
const optionLabels = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('ReportWeekSelector', () => {
  it('lists closed weeks older than last week, newest first, at most 20', async () => {
    // W45 (last week) down to W21: 25 closed weeks.
    serve(Array.from({ length: 25 }, (_, i) => cycle(45 - i)))
    renderSelector()
    openPastWeeks()
    await waitFor(() => expect(optionLabels()).toHaveLength(20))
    const labels = optionLabels()
    expect(labels[0]).toBe('2026-W44 · Oct 26–30')
    expect(labels).not.toContain(expect.stringContaining('2026-W45'))
    expect(labels[19]).toMatch(/^2026-W25 /)
  })

  it('says so when there are no older weeks', async () => {
    serve([cycle(45)])
    renderSelector()
    openPastWeeks()
    expect(await screen.findByText('No older weeks yet.')).toBeInTheDocument()
  })

  it('selects This week or Last week and reports picks', async () => {
    serve(Array.from({ length: 3 }, (_, i) => cycle(45 - i)))
    const onSelect = renderSelector({ week: 'previous', cycleKey: '2026-W45' })
    expect(screen.getByRole('radiogroup', { name: 'Report week' })).toBeInTheDocument()
    expect(document.querySelector('.ant-segmented-item-selected')?.textContent).toBe('Last week')

    fireEvent.click(screen.getByText('This week'))
    expect(onSelect).toHaveBeenLastCalledWith(undefined)

    openPastWeeks()
    await waitFor(() => expect(optionLabels()).toHaveLength(2))
    fireEvent.click(screen.getByText('2026-W44 · Oct 26–30'))
    expect(onSelect).toHaveBeenLastCalledWith('2026-W44')
  })

  it('selects no segment for a past week and shows its key in Past weeks', async () => {
    serve([cycle(45), cycle(44)])
    renderSelector({ week: 'past', cycleKey: '2026-W44' })
    expect(document.querySelector('.ant-segmented-item-selected')).toBeNull()
  })
})
