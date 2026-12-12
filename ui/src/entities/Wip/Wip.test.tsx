import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import {
  LimitOverrideTag,
  OverWipTag,
  ReviewQueueAlert,
  WipHistoryPopover,
  wipLimitsSentence,
  wipWarningLines,
  type TeamSettingsChange,
  type WipWarning,
} from '.'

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

const ANDREW = { id: 1, name: 'Andrew' }

const change = (
  id: number,
  field: string,
  old_value: number | null,
  new_value: number | null,
  over: Partial<TeamSettingsChange> = {},
): TeamSettingsChange => ({
  id,
  field,
  old_value,
  new_value,
  changed_by: ANDREW,
  changed_at: '2026-11-08T11:02:00Z',
  subject_user: null,
  ...over,
})

const fetchMock = vi.fn()
const userGets = () =>
  fetchMock.mock.calls.filter(([req]) => new URL((req as Request).url).pathname.endsWith('/users'))
    .length

const renderPopover = (history: TeamSettingsChange[]) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <App>
        <WipHistoryPopover history={history} />
      </App>
    </Provider>,
  )
}

const openHistory = () => fireEvent.click(screen.getByRole('button', { name: 'History' }))

beforeEach(() => {
  fetchMock.mockReset()
  fetchMock.mockImplementation(async (input: unknown) => {
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    if (path === '/users') {
      return json(200, [
        { id: 3, username: 'ivan', name: 'Ivan', role: 'member', is_active: true },
      ])
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('wipLimitsSentence', () => {
  it('reads the three limits as one line', () => {
    expect(wipLimitsSentence({ person_limit: 1, blocked_extra: 1, review_limit: 5 })).toBe(
      'WIP limits: 1 per person (+1 when blocked) · review queue 5',
    )
  })

  it('leaves out the blocked part when the extra is 0', () => {
    expect(wipLimitsSentence({ person_limit: 2, blocked_extra: 0, review_limit: 7 })).toBe(
      'WIP limits: 2 per person · review queue 7',
    )
  })
})

describe('WipHistoryPopover', () => {
  it('lists who changed which limit, newest first, with the app timestamp', async () => {
    renderPopover([
      change(4, 'wip_review_limit', 5, 7, { changed_at: '2026-11-08T14:02:00Z' }),
      change(3, 'wip_person_limit', null, 2),
      change(2, 'wip_blocked_extra', 1, null),
      change(1, 'override:2', null, 2, { subject_user: { id: 2, name: 'Olya' } }),
    ])
    openHistory()
    const rows = await screen.findAllByTestId('wip-history-row')
    expect(rows.map((r) => r.firstElementChild?.textContent)).toEqual([
      'Andrew changed review queue 5 → 7',
      'Andrew changed per-person limit default → 2',
      'Andrew changed extra when blocked 1 → default',
      "Andrew changed Olya's limit none → 2",
    ])
    expect(rows[0].lastElementChild?.textContent).toBe(formatTimestamp('2026-11-08T14:02:00Z'))
    // subject_user was there for every override row: the users list is never fetched.
    expect(userGets()).toBe(0)
  })

  it("says 'a teammate' for an override row without subject_user, and never loads the users list", async () => {
    renderPopover([change(1, 'override:9', null, 3)])
    openHistory()
    expect(await screen.findByText("Andrew changed a teammate's limit none → 3")).toBeInTheDocument()
    expect(userGets()).toBe(0)
  })

  it('says there are no changes yet when the history is empty', async () => {
    renderPopover([])
    openHistory()
    expect(
      await screen.findByText('No changes yet. The limits are the server defaults.'),
    ).toBeInTheDocument()
  })

  it('ends a full history of 20 rows with a footer', async () => {
    const rows = (n: number) =>
      Array.from({ length: n }, (_, i) => change(n - i, 'wip_review_limit', 5 + i, 6 + i))
    renderPopover(rows(20))
    openHistory()
    expect(await screen.findAllByTestId('wip-history-row')).toHaveLength(20)
    expect(screen.getByText('Showing the last 20 changes.')).toBeInTheDocument()
  })

  it('shows no footer under 20 rows', async () => {
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    openHistory()
    await screen.findAllByTestId('wip-history-row')
    expect(screen.queryByText('Showing the last 20 changes.')).not.toBeInTheDocument()
  })

  it('renders names as text, never as markup', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    renderPopover([change(1, 'wip_review_limit', 5, 6, { changed_by: { id: 1, name: evil } })])
    openHistory()
    expect(await screen.findByText(`${evil} changed review queue 5 → 6`)).toBeInTheDocument()
    expect(document.querySelector('img[src="x"]')).toBeNull()
  })

  it('opens as a named dialog that takes focus, so its scroll area is keyboard-reachable', async () => {
    renderPopover(Array.from({ length: 20 }, (_, i) => change(i + 1, 'wip_review_limit', 5, 6)))
    openHistory()
    const dialog = await screen.findByRole('dialog', { name: 'WIP limit history' })
    expect(dialog).toHaveAttribute('tabindex', '-1')
    await waitFor(() => expect(dialog).toHaveFocus())
    expect(within(dialog).getAllByTestId('wip-history-row')).toHaveLength(20)
  })

  it('closes on Esc and gives focus back to the History link', async () => {
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    const link = screen.getByRole('button', { name: 'History' })
    openHistory()
    await screen.findAllByTestId('wip-history-row')
    expect(link).toHaveAttribute('aria-expanded', 'true')
    fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' })
    await waitFor(() => expect(link).toHaveAttribute('aria-expanded', 'false'))
    expect(link).toHaveFocus()
  })

  it('gives focus back to the History link when an outside click closes it', async () => {
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    const link = screen.getByRole('button', { name: 'History' })
    openHistory()
    const dialog = await screen.findByRole('dialog', { name: 'WIP limit history' })
    await waitFor(() => expect(dialog).toHaveFocus())
    const focus = vi.spyOn(link, 'focus')
    // A click on the page background: focus drops to <body> as the panel hides.
    fireEvent.mouseDown(document.body)
    dialog.blur()
    await waitFor(() => expect(link).toHaveAttribute('aria-expanded', 'false'))
    await waitFor(() => expect(link).toHaveFocus())
    // R3 IN-04: without scrolling the page back to the link.
    expect(focus).toHaveBeenCalledWith({ preventScroll: true })
  })

  it('is aria-modal while open, since Tab stays inside it (R3 IN-04)', async () => {
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    openHistory()
    const dialog = await screen.findByRole('dialog', { name: 'WIP limit history' })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
  })

  it('leaves focus on another control an outside click focused', async () => {
    render(
      <>
        <button type="button">Elsewhere</button>
      </>,
    )
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    const other = screen.getByRole('button', { name: 'Elsewhere' })
    const link = screen.getByRole('button', { name: 'History' })
    openHistory()
    const dialog = await screen.findByRole('dialog', { name: 'WIP limit history' })
    await waitFor(() => expect(dialog).toHaveFocus())
    fireEvent.mouseDown(other)
    other.focus()
    await waitFor(() => expect(link).toHaveAttribute('aria-expanded', 'false'))
    await new Promise((r) => setTimeout(r, 20))
    expect(other).toHaveFocus()
  })

  it('keeps Tab and Shift+Tab inside the open panel', async () => {
    renderPopover([change(1, 'wip_review_limit', 5, 6)])
    openHistory()
    const dialog = await screen.findByRole('dialog', { name: 'WIP limit history' })
    await waitFor(() => expect(dialog).toHaveFocus())
    expect(fireEvent.keyDown(dialog, { key: 'Tab' })).toBe(false)
    expect(dialog).toHaveFocus()
    expect(fireEvent.keyDown(dialog, { key: 'Tab', shiftKey: true })).toBe(false)
    expect(dialog).toHaveFocus()
    expect(screen.getByRole('button', { name: 'History' })).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('ReviewQueueAlert (D-07, UI-SPEC U8, U9)', () => {
  const renderAlert = (count: number, limit = 5) =>
    render(
      <MemoryRouter>
        <ReviewQueueAlert review={{ count, limit, full: count >= limit, over: count > limit }} />
      </MemoryRouter>,
    )

  it('says nothing while the queue is below its limit', () => {
    renderAlert(4)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.queryByText(/Review queue/)).not.toBeInTheDocument()
  })

  it('says the queue is full at its limit, as a warning', () => {
    renderAlert(5)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveClass('ant-alert-warning')
    expect(within(alert).getByText('Review queue is full (5/5). Review first.')).toBeInTheDocument()
  })

  it('says the queue is over its limit past it', () => {
    renderAlert(6)
    expect(
      screen.getByText('Review queue is over its limit (6/5). Review first.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Review queue is full/)).not.toBeInTheDocument()
  })

  it('links to the In review list on the Active page', () => {
    renderAlert(5)
    expect(screen.getByRole('link', { name: 'Open review queue' })).toHaveAttribute(
      'href',
      '/active?status=IN_REVIEW',
    )
  })
})

describe('OverWipTag (D-07, UI-SPEC U10)', () => {
  const MEANING = '2 tickets in progress or blocked; the limit is 1. Taking more still works.'

  it('reads "Over WIP · 2/1" in red outlined with a warning icon, its meaning as the label', () => {
    render(<OverWipTag count={2} limit={1} />)
    const tag = screen.getByRole('img', { name: `Over WIP: ${MEANING}` })
    expect(tag).toHaveTextContent('Over WIP · 2/1')
    expect(tag).toHaveClass('ant-tag-error')
    expect(tag).toHaveClass('ant-tag-outlined')
    const icon = tag.querySelector('.anticon-warning')
    expect(icon).not.toBeNull()
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('explains it in a tooltip: taking more still works', async () => {
    render(<OverWipTag count={2} limit={1} />)
    fireEvent.mouseEnter(screen.getByRole('img', { name: /^Over WIP/ }))
    expect(await screen.findByText(MEANING)).toBeInTheDocument()
  })

  it('uses the singular for one ticket', () => {
    render(<OverWipTag count={1} limit={0} />)
    expect(
      screen.getByRole('img', {
        name: 'Over WIP: 1 ticket in progress or blocked; the limit is 0. Taking more still works.',
      }),
    ).toHaveTextContent('Over WIP · 1/0')
  })
})

describe('LimitOverrideTag (D-01c, UI-SPEC U10)', () => {
  const MEANING = 'A lead set a personal WIP limit of 2 (team limit 1).'

  it('reads "limit 2" as a neutral outlined tag with no icon, its meaning as the label', () => {
    render(<LimitOverrideTag limit={2} teamLimit={1} />)
    const tag = screen.getByRole('img', { name: MEANING })
    expect(tag).toHaveTextContent(/^limit 2$/)
    expect(tag).toHaveClass('ant-tag-outlined')
    expect(tag.className).not.toMatch(/ant-tag-(error|red|volcano|warning)/)
    expect(tag.querySelector('.anticon')).toBeNull()
  })

  it('explains who set it in a tooltip', async () => {
    render(<LimitOverrideTag limit={2} teamLimit={1} />)
    fireEvent.mouseEnter(screen.getByRole('img', { name: MEANING }))
    expect(await screen.findByRole('tooltip')).toHaveTextContent(MEANING)
  })
})

describe('wipWarningLines (D-06, UI-SPEC "WIP warning toast", U7)', () => {
  const ME = 2
  const names = new Map([[3, 'Bob']])
  const nameOf = (id: number) => names.get(id)
  const person = (user_id: number, count: number, limit: number, name: string | null = null): WipWarning => ({
    kind: 'person',
    user_id,
    name,
    count,
    limit,
  })

  it('tells the actor to finish one first', () => {
    expect(wipWarningLines([person(ME, 2, 1)], ME, nameOf)).toEqual([
      'WIP warning: you now have 2 tickets in progress (limit 1). Finish or move one before starting another.',
    ])
  })

  it("names another assignee in the third person, from the users list first", () => {
    expect(wipWarningLines([person(3, 3, 2, 'Robert')], ME, nameOf)).toEqual([
      'WIP warning: Bob now has 3 tickets in progress (limit 2).',
    ])
  })

  it("falls back to the server's name, then 'a teammate'", () => {
    expect(wipWarningLines([person(9, 2, 1, 'Dana'), person(10, 2, 1)], ME, nameOf)).toEqual([
      'WIP warning: Dana now has 2 tickets in progress (limit 1).',
      'WIP warning: a teammate now has 2 tickets in progress (limit 1).',
    ])
  })

  it('reads the review queue line', () => {
    expect(
      wipWarningLines([{ kind: 'review', user_id: null, name: null, count: 6, limit: 5 }], ME, nameOf),
    ).toEqual(['WIP warning: review queue is over its limit (6/5). Review first.'])
  })

  it("keeps the server's order: actor, roster, then the review queue", () => {
    const lines = wipWarningLines(
      [person(ME, 2, 1), person(3, 2, 1), { kind: 'review', count: 6, limit: 5 }],
      ME,
      nameOf,
    )
    expect(lines.map((l) => l.split(' ')[2])).toEqual(['you', 'Bob', 'review'])
  })

  it('without a signed-in user, no line says "you"', () => {
    expect(wipWarningLines([person(ME, 2, 1)], undefined, nameOf)).toEqual([
      'WIP warning: a teammate now has 2 tickets in progress (limit 1).',
    ])
  })

  it('returns no lines for no warnings', () => {
    expect(wipWarningLines([], ME, nameOf)).toEqual([])
  })
})
