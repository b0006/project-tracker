import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TeamPr } from '@/entities/GitHub'
import type { MentionRow } from '@/entities/Team'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ReviewsRequestedPanel } from './index'
import { WaitingOnYouPanel } from './WaitingOnYouPanel'

// AntD's ellipsis measures text; jsdom has no ResizeObserver.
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

const mention = (id: number, over: Partial<MentionRow> = {}): MentionRow => ({
  notification_id: 100 + id,
  ticket_id: 40 + id,
  ticket_key: `UL-${40 + id}`,
  title: `Ticket ${40 + id}`,
  actor: { username: 'bob', name: 'Bob' },
  excerpt: `@me can you look at ${40 + id}?`,
  day: '2026-11-12',
  created_at: '2026-11-12T10:00:00Z',
  ...over,
})

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

const serve = () => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    requests.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    if (path === '/notifications/read') return new Response(null, { status: 204 })
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const reads = () => requests.filter((r) => r.method === 'POST' && r.path === '/notifications/read')

const renderPanel = (items: MentionRow[] | undefined, today = '2026-11-12') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/']}>
        <App>
          <Routes>
            <Route path="/" element={<WaitingOnYouPanel items={items} today={today} />} />
            <Route path="/tickets/:ref" element={<div>Ticket page</div>} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  serve()
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

describe('WaitingOnYouPanel', () => {
  it('lists one row per unread mention in the server order', () => {
    renderPanel([mention(2), mention(1, { day: '2026-11-11' })])
    const links = screen.getAllByRole('link').map((a) => a.textContent)
    expect(links).toEqual(['Ticket 42', 'Ticket 41'])
  })

  it('shows key, title link, who mentioned me and when, and the excerpt', () => {
    renderPanel([mention(2), mention(1, { day: '2026-11-11', actor: { username: 'ann', name: 'Ann' } })])
    const link = screen.getByRole('link', { name: 'Ticket 42' })
    expect(link).toHaveAttribute('href', '/tickets/UL-42')
    expect(link).toHaveAttribute('title', 'Ticket 42')
    expect(screen.getByText('UL-42')).toBeInTheDocument()
    expect(screen.getByText('Bob mentioned you · today')).toBeInTheDocument()
    expect(screen.getByText('Ann mentioned you · yesterday')).toBeInTheDocument()
    expect(screen.getByText('@me can you look at 42?')).toBeInTheDocument()
  })

  it('names the ticket on the mark-read button', () => {
    renderPanel([mention(2)])
    expect(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })).toBeInTheDocument()
  })

  it('marks the mention read once, with its notification id, and shows no toast', async () => {
    renderPanel([mention(2)])
    const btn = screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })
    fireEvent.click(btn)
    fireEvent.click(btn)
    await waitFor(() => expect(reads()).toHaveLength(1))
    expect(reads()[0].body).toEqual({ ids: [102] })
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  // UI2-WR-02: the row stays until the /me/work refetch removes it; the guard must hold until then.
  it('sends no second mark-read after the first one succeeds and the row is still shown', async () => {
    renderPanel([mention(2)])
    const btn = screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' })
    fireEvent.click(btn)
    await waitFor(() => expect(reads()).toHaveLength(1))
    await new Promise((r) => setTimeout(r, 20))
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    await new Promise((r) => setTimeout(r, 20))
    expect(reads()).toHaveLength(1)
  })

  it('lets me retry after a failed mark-read and says it failed', async () => {
    fetchMock.mockImplementationOnce(async (input: unknown) => {
      const req = input as Request
      requests.push({ method: req.method, path: new URL(req.url).pathname.replace(/^\/api\/v1/, ''), body: null })
      return json(500, { detail: 'boom' })
    })
    renderPanel([mention(2)])
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    expect(await screen.findByText("Couldn't mark it as read. Try again.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Mark the mention on UL-42 as read' }))
    await waitFor(() => expect(reads()).toHaveLength(2))
  })

  it('marks the mention read when I open the ticket from it', async () => {
    renderPanel([mention(2)])
    fireEvent.click(screen.getByRole('link', { name: 'Ticket 42' }))
    expect(await screen.findByText('Ticket page')).toBeInTheDocument()
    await waitFor(() => expect(reads()).toHaveLength(1))
    expect(reads()[0].body).toEqual({ ids: [102] })
  })

  it('says nothing is waiting when the list is empty', () => {
    renderPanel([])
    expect(screen.getByText('Nothing is waiting on you.')).toBeInTheDocument()
  })

  it('shows a skeleton while loading', () => {
    renderPanel(undefined)
    expect(screen.getByText('Waiting on you')).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeNull()
  })

  it('falls back to the username, then to someone, for the actor', () => {
    renderPanel([
      mention(2, { actor: { username: 'bob', name: '' } }),
      mention(1, { actor: null }),
    ])
    expect(screen.getByText('bob mentioned you · today')).toBeInTheDocument()
    expect(screen.getByText('Someone mentioned you · today')).toBeInTheDocument()
  })

  it('renders an HTML excerpt as literal text, never as markup (backstop)', () => {
    renderPanel([mention(2, { excerpt: '<img src=x onerror=alert(1)>' })])
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('keeps titles and excerpts to one line', () => {
    renderPanel([mention(2, { excerpt: 'x'.repeat(400) })])
    const row = screen.getByRole('link', { name: 'Ticket 42' }).closest('[data-mention-row]') as HTMLElement
    expect(row).not.toBeNull()
    expect(screen.getByRole('link', { name: 'Ticket 42' })).toHaveStyle({ whiteSpace: 'nowrap' })
    expect(within(row).getByText('x'.repeat(400))).toHaveClass('ant-typography-ellipsis')
  })
})

const reviewPr = (number: number, title: string, over: Partial<TeamPr> = {}): TeamPr => ({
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
  author: { login: 'bob-dev', name: 'Bob', user_id: 4 },
  waiting_days: null,
  requested_on: '2026-11-12',
  updated_at: '2026-11-12T10:00:00Z',
  ...over,
})

const renderReviews = (props: Parameters<typeof ReviewsRequestedPanel>[0]) =>
  render(
    <MemoryRouter>
      <ReviewsRequestedPanel {...props} />
    </MemoryRouter>,
  )

describe('ReviewsRequestedPanel (D-26, U13)', () => {
  it('lists the reviews asked of me in server order with key, author and the requested day', () => {
    renderReviews({
      items: [
        reviewPr(42, 'Login page', { requested_on: '2026-11-12' }),
        reviewPr(43, 'Search API', { requested_on: '2026-11-11', author: { login: 'zed', name: null, user_id: null } }),
      ],
      hasHandle: true,
      today: '2026-11-12',
    })
    expect(screen.getByText('Reviews requested')).toBeInTheDocument()
    const titles = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('target') === '_blank')
      .map((a) => a.textContent)
    expect(titles).toEqual(['Login page', 'Search API'])
    expect(screen.getByText('requested today')).toBeInTheDocument()
    expect(screen.getByText('requested yesterday')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'UL-42' })).toHaveAttribute('href', '/tickets/UL-42')
    expect(screen.getByText('project-tracker#43')).toBeInTheDocument()
    expect(screen.getByText('Bob')).toBeInTheDocument()
    expect(screen.getByText('@zed')).toBeInTheDocument()
  })

  it('says no reviews are requested when my handle is set', () => {
    renderReviews({ items: [], hasHandle: true, today: '2026-11-12' })
    expect(screen.getByText('No reviews requested from you.')).toBeInTheDocument()
  })

  it('explains the empty list when my GitHub handle is not set', () => {
    renderReviews({ items: [], hasHandle: false, today: '2026-11-12' })
    expect(
      screen.getByText('Review requests show up here once your lead adds your GitHub handle.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('No reviews requested from you.')).not.toBeInTheDocument()
  })

  it('shows a skeleton while loading', () => {
    renderReviews({ items: undefined, hasHandle: true })
    expect(screen.getByText('Reviews requested')).toBeInTheDocument()
    expect(document.querySelector('.ant-skeleton')).not.toBeNull()
  })

  it('renders a markup title as literal text and never shows a count', () => {
    renderReviews({
      items: [reviewPr(44, '<img src=x onerror=alert(1)>'), reviewPr(45, 'Second')],
      hasHandle: true,
      today: '2026-11-12',
    })
    expect(document.querySelector('img')).toBeNull()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    const head = screen.getByText('Reviews requested', { selector: '.ant-card-head-title' })
    expect(head.closest('.ant-card-head')?.textContent).toBe('Reviews requested')
  })
})
