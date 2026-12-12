import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { useState } from 'react'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TicketFilterBar, type Filters } from './TicketFilterBar'
import { cycleListEmptyText, cycleSegmentValue, cycleTagLabel } from './cycleFilter'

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

const cycle = (key: string, first: string, last: string) => ({
  cycle: {
    id: 1,
    key,
    iso_year: 2026,
    iso_week: Number(key.slice(-2)),
    status: 'active',
    starts_at: '2026-11-08T21:00:00Z',
    ends_at: '2026-11-15T21:00:00Z',
    first_day: first,
    last_day: last,
    closed_at: null,
    is_current: true,
    is_next: false,
    summary: null,
  },
  tickets: [],
  counts: { tickets: 0, done: 0, unassigned: 0 },
})

const fetchMock = vi.fn()

const serveCycles = (pending = false) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    if (path === '/users') return json(200, [])
    if (path.startsWith('/cycles/')) {
      if (pending) return new Promise(() => {})
      return path === '/cycles/next'
        ? json(200, cycle('2026-W47', '2026-11-16', '2026-11-20'))
        : json(200, cycle('2026-W46', '2026-11-09', '2026-11-13'))
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const changes: Filters[] = []

// A controlled host, like the pages: the URL there, local state here.
const Host = ({ initial }: { initial: Filters }) => {
  const [value, setValue] = useState<Filters>(initial)
  return (
    <TicketFilterBar
      value={value}
      onChange={(next) => {
        changes.push(next)
        setValue(next)
      }}
    />
  )
}

const renderBar = (initial: Filters = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <App>
        <Host initial={initial} />
      </App>
    </Provider>,
  )
}

const selectedSegment = () =>
  document.querySelector('.ant-segmented-item-selected')?.textContent ?? null

beforeEach(() => {
  fetchMock.mockReset()
  changes.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('cycleFilter helpers', () => {
  it('maps URL values to the Segmented, the tag and the list empty text', () => {
    expect(cycleSegmentValue(undefined)).toBe('all')
    expect(cycleSegmentValue('current')).toBe('current')
    expect(cycleSegmentValue('next')).toBe('next')
    expect(cycleSegmentValue('2026-W45')).toBe('')
    expect(cycleTagLabel(undefined)).toBeNull()
    expect(cycleTagLabel('current')).toBeNull()
    expect(cycleTagLabel('2026-W45')).toBe('Cycle: 2026-W45')
    expect(cycleTagLabel('none')).toBe('Not in a cycle')
    expect(cycleListEmptyText('current')).toBe(
      "No tickets in this week's cycle match these filters.",
    )
    expect(cycleListEmptyText('next')).toBe("No tickets in next week's cycle match these filters.")
    expect(cycleListEmptyText(undefined)).toBeUndefined()
  })
})

describe('TicketFilterBar: the cycle Segmented', () => {
  it('comes first, is labelled Cycle and defaults to All', () => {
    serveCycles()
    renderBar()
    const group = screen.getByRole('radiogroup', { name: 'Cycle' })
    expect(group).toBeInTheDocument()
    expect(selectedSegment()).toBe('All')
    // First item in the bar: nothing precedes the Segmented.
    const firstItem = document.querySelector('.ant-space-item')
    expect(firstItem?.contains(group)).toBe(true)
  })

  it('This week sets cycle=current, Next week cycle=next, All removes it', async () => {
    serveCycles()
    renderBar({ area: 'FRONTEND' })
    fireEvent.click(screen.getByText('This week'))
    expect(changes.at(-1)).toEqual({ area: 'FRONTEND', cycle: 'current' })
    await waitFor(() => expect(selectedSegment()).toBe('This week'))
    fireEvent.click(screen.getByText('Next week'))
    expect(changes.at(-1)).toEqual({ area: 'FRONTEND', cycle: 'next' })
    fireEvent.click(screen.getByText('All'))
    expect(changes.at(-1)).toEqual({ area: 'FRONTEND' })
    expect('cycle' in changes.at(-1)!).toBe(false)
  })

  it('an unrecognised key shows no selection and a closable tag that returns to All', async () => {
    serveCycles()
    renderBar({ cycle: '2026-W45' })
    expect(selectedSegment()).toBeNull()
    const tag = screen.getByText('Cycle: 2026-W45').closest('.ant-tag')!
    fireEvent.click(tag.querySelector('.ant-tag-close-icon')!)
    expect(changes.at(-1)).toEqual({})
    await waitFor(() => expect(selectedSegment()).toBe('All'))
    expect(screen.queryByText('Cycle: 2026-W45')).not.toBeInTheDocument()
  })

  it('?cycle=none reads "Not in a cycle"', () => {
    serveCycles()
    renderBar({ cycle: 'none' })
    expect(selectedSegment()).toBeNull()
    expect(screen.getByText('Not in a cycle')).toBeInTheDocument()
  })

  it('option tooltips name the key and the Mon–Fri range once the cycles load', async () => {
    serveCycles()
    renderBar()
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([r]) => (r as Request).url.endsWith('/cycles/next'))).toBe(
        true,
      ),
    )
    // Let both cycle queries settle before hovering.
    await act(async () => {
      await new Promise((r) => setTimeout(r, 50))
    })
    fireEvent.mouseEnter(screen.getByText('This week').closest('.ant-segmented-item')!)
    expect(await screen.findByText('2026-W46 · Nov 9–13')).toBeInTheDocument()
    fireEvent.mouseEnter(screen.getByText('Next week').closest('.ant-segmented-item')!)
    expect(await screen.findByText('2026-W47 · Nov 16–20')).toBeInTheDocument()
  })

  it('omits the tooltips while the cycles load, and the control still works', async () => {
    serveCycles(true)
    renderBar()
    fireEvent.mouseEnter(screen.getByText('This week').closest('.ant-segmented-item')!)
    await act(async () => {
      await new Promise((r) => setTimeout(r, 300))
    })
    expect(screen.queryByText(/2026-W46 ·/)).not.toBeInTheDocument()
    expect(document.querySelector('.ant-tooltip')).toBeNull()
    fireEvent.click(screen.getByText('This week'))
    expect(changes.at(-1)).toEqual({ cycle: 'current' })
  })

  it('showCycle={false} hides the control', () => {
    serveCycles()
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <TicketFilterBar value={{}} onChange={() => {}} showCycle={false} />
      </Provider>,
    )
    expect(screen.queryByRole('radiogroup', { name: 'Cycle' })).not.toBeInTheDocument()
  })
})
