import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { QuickOpen } from './QuickOpen'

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

// AntD's AutoComplete, Modal and Select measure themselves; jsdom has no ResizeObserver.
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

const urlOf = (input: unknown) => new URL(input instanceof Request ? input.url : String(input))

const ticket = (id: number, title: string) => ({
  id,
  key: `UL-${id}`,
  branch_name: `feat/UL-${id}-x`,
  title,
  body_md: '',
  area: 'FRONTEND',
  status: 'TODO',
  priority: 'MEDIUM',
  type: 'TASK',
  assignees: [],
  reporter_id: 1,
  labels: [],
  due_date: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  closed_at: null,
})

const hit = (over: Record<string, unknown>) => ({
  kind: 'ticket',
  ticket_id: 1,
  ticket_key: 'UL-1',
  id: 1,
  title: 'T',
  snippet: '',
  rank: -1,
  created_at: '2026-11-01T10:00:00Z',
  exact: false,
  ...over,
})

const Location = () => <div data-testid="location">{useLocation().pathname}</div>

const renderQuickOpen = (onClose = vi.fn()) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/board']}>
        <App>
          <QuickOpen open onClose={onClose} />
          <Location />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { onClose }
}

const input = () => screen.getByRole('combobox', { name: 'Search tickets or jump to a key' })
const type = (value: string) => fireEvent.change(input(), { target: { value } })
const pressEnter = () => fireEvent.keyDown(input(), { key: 'Enter', code: 'Enter', keyCode: 13 })
// AntD's test-mode ids are all "test-id", so the dialog's aria-labelledby can't name it; find the
// create modal by its title instead.
const createDialog = async () =>
  (await screen.findByText('New ticket', { selector: '.ant-modal-title' })).closest(
    '[role="dialog"]',
  ) as HTMLElement
const listbox = () => document.querySelector('.ant-select-dropdown') as HTMLElement

describe('QuickOpen', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    fetchMock.mockImplementation(async () => json(200, []))
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('with an empty query the only row is New ticket, and Enter opens the create modal', async () => {
    const { onClose } = renderQuickOpen()
    expect(input()).toHaveAttribute('placeholder', 'Type UL-42 or search tickets…')
    await waitFor(() => expect(within(listbox()).getByText('New ticket')).toBeInTheDocument())
    expect(listbox().querySelectorAll('.ant-select-item-option')).toHaveLength(1)
    pressEnter()
    expect(onClose).toHaveBeenCalled()
    expect(await createDialog()).toBeInTheDocument()
  })

  it.each(['UL-42', 'ul-42', '42', '#42'])('a ref query %j shows UL-42 first and Enter opens /tickets/UL-42', async (q) => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/tickets/42') ? json(200, ticket(42, 'Fix login')) : json(200, []),
    )
    const { onClose } = renderQuickOpen()
    type(q)
    expect(await within(listbox()).findByText('Fix login')).toBeInTheDocument()
    expect(within(listbox()).getByText('Open ticket')).toBeInTheDocument()
    expect(within(listbox()).getByText('UL-42')).toBeInTheDocument()
    pressEnter()
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-42'))
    expect(onClose).toHaveBeenCalled()
  })

  it('a missing key shows a disabled "doesn\'t exist" row', async () => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/tickets/9')
        ? json(404, { detail: 'Ticket not found', code: 'not_found' })
        : json(200, []),
    )
    renderQuickOpen()
    type('UL-9')
    const row = await within(listbox()).findByText("UL-9 doesn't exist.")
    expect(row.closest('.ant-select-item-option')).toHaveClass('ant-select-item-option-disabled')
    pressEnter()
    expect(screen.getByTestId('location')).toHaveTextContent('/board')
  })

  it('free text searches after the debounce, groups hits, collapses duplicates and ends with New ticket “query”', async () => {
    fetchMock.mockImplementation(async (req: unknown) => {
      const url = urlOf(req)
      if (url.pathname.endsWith('/search')) {
        return json(200, {
          items: [
            hit({ ticket_id: 3, ticket_key: 'UL-3', id: 3, title: 'Login page', snippet: '<b>login</b> page' }),
            hit({ kind: 'comment', ticket_id: 3, ticket_key: 'UL-3', id: 70, title: 'Login page', snippet: 'dup' }),
            hit({ kind: 'comment', ticket_id: 5, ticket_key: 'UL-5', id: 71, title: 'SSO', snippet: 'the <b>login</b> flow' }),
          ],
          total: 3,
          limit: 8,
        })
      }
      return json(200, [])
    })
    renderQuickOpen()
    type('login')

    expect(await within(listbox()).findByText('Login page')).toBeInTheDocument()
    const searchCall = fetchMock.mock.calls.map(([r]) => urlOf(r)).find((u) => u.pathname.endsWith('/search'))
    expect(searchCall?.searchParams.get('q')).toBe('login')
    expect(searchCall?.searchParams.get('limit')).toBe('8')

    const box = listbox()
    expect(within(box).getByText('Tickets')).toBeInTheDocument()
    expect(within(box).getByText('Comments')).toBeInTheDocument()
    expect(within(box).getAllByText('UL-3')).toHaveLength(1)
    expect(within(box).queryByText('dup')).toBeNull()
    expect(within(box).getByText('SSO')).toBeInTheDocument()
    expect(within(box).getByText(/comment ·/)).toBeInTheDocument()
    expect(within(box).getByText('New ticket “login”')).toBeInTheDocument()

    const options = box.querySelectorAll('.ant-select-item-option')
    expect(options[options.length - 1]).toHaveTextContent('New ticket “login”')

    fireEvent.click(within(box).getByText('New ticket “login”'))
    const dialog = await createDialog()
    await waitFor(() => expect(within(dialog).getByPlaceholderText('Short, imperative title')).toHaveValue('login'))
  })

  it('renders snippet <b> markers as strong text and never as HTML (held-out injection case)', async () => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/search')
        ? json(200, {
            items: [hit({ title: 'Evil', snippet: '<b>log</b>in <img src=x onerror=alert(1)>' })],
            total: 1,
            limit: 8,
          })
        : json(200, []),
    )
    renderQuickOpen()
    type('log')
    const strong = await within(listbox()).findByText('log')
    expect(strong.tagName).toBe('STRONG')
    expect(within(listbox()).getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('no hits shows the no-match copy and keeps the New ticket row', async () => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/search') ? json(200, { items: [], total: 0, limit: 8 }) : json(200, []),
    )
    renderQuickOpen()
    type('zzz')
    expect(await within(listbox()).findByText('No tickets match “zzz”.')).toBeInTheDocument()
    expect(within(listbox()).getByText('New ticket “zzz”')).toBeInTheDocument()
  })

  it('a search failure shows the could-not-search copy', async () => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/search') ? json(500, { detail: 'boom' }) : json(200, []),
    )
    renderQuickOpen()
    type('broken')
    expect(
      await within(listbox()).findByText("Couldn't search. Check your connection and try again."),
    ).toBeInTheDocument()
  })

  it('Enter while a search is pending opens nothing; once the hits land, Enter opens the first one (WR-UI-02)', async () => {
    let release: () => void = () => {}
    const gate = new Promise<void>((r) => {
      release = r
    })
    fetchMock.mockImplementation(async (req: unknown) => {
      const url = urlOf(req)
      if (url.pathname.endsWith('/search')) {
        await gate
        return json(200, {
          items: [hit({ ticket_id: 3, ticket_key: 'UL-3', id: 3, title: 'Login page', snippet: '' })],
          total: 1,
          limit: 8,
        })
      }
      return json(200, [])
    })
    const { onClose } = renderQuickOpen()
    type('login')
    // Inside the debounce, then with the request in flight: the New-ticket row is on screen, but
    // Enter must not pick it.
    expect(within(listbox()).getByText('New ticket “login”')).toBeInTheDocument()
    pressEnter()
    await act(() => new Promise((r) => setTimeout(r, 300)))
    expect(fetchMock.mock.calls.some(([r]) => urlOf(r).pathname.endsWith('/search'))).toBe(true)
    pressEnter()
    await act(async () => {})
    expect(onClose).not.toHaveBeenCalled()
    expect(screen.queryByText('New ticket', { selector: '.ant-modal-title' })).toBeNull()

    release()
    expect(await within(listbox()).findByText('Login page')).toBeInTheDocument()
    pressEnter()
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/tickets/UL-3'))
  })

  it('a click on New ticket “query” still works while the search is pending', async () => {
    fetchMock.mockImplementation(async (req: unknown) =>
      urlOf(req).pathname.endsWith('/search') ? new Promise<Response>(() => {}) : json(200, []),
    )
    renderQuickOpen()
    type('login')
    fireEvent.click(within(listbox()).getByText('New ticket “login”'))
    const dialog = await createDialog()
    await waitFor(() => expect(within(dialog).getByPlaceholderText('Short, imperative title')).toHaveValue('login'))
  })

  it('does not search a single character', async () => {
    renderQuickOpen()
    type('a')
    await act(() => new Promise((r) => setTimeout(r, 350)))
    expect(fetchMock.mock.calls.some(([r]) => urlOf(r).pathname.endsWith('/search'))).toBe(false)
    expect(within(listbox()).getByText('New ticket “a”')).toBeInTheDocument()
  })
})
