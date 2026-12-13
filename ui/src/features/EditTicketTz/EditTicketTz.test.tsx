import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { useState } from 'react'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTicketQuery, usePatchTicketMutation } from '@/entities/Ticket'
import type { TzItemRow } from '@/entities/TzItem'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { EditTicketTz } from './EditTicketTz'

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

// AntD's Select measures itself; jsdom has no ResizeObserver.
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

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))

const tzRow = (code: string, text: string, over: Partial<TzItemRow> = {}): TzItemRow => {
  const section = code.split('-')[1]
  return {
    code,
    optional: false,
    required: true,
    section,
    section_title: section === 'CHAT' ? 'Чат' : 'Фронтенд',
    spec_line: null,
    status: 'NOT_STARTED',
    status_set_at: null,
    suggested_status: 'NOT_STARTED',
    suggestion_differs: false,
    text,
    tickets: [],
    ...over,
  }
}

const ITEMS: TzItemRow[] = [
  tzRow('TZ-CHAT-03', 'Создание каналов и личных сообщений'),
  tzRow('TZ-CHAT-04', 'Поиск по сообщениям'),
  tzRow('TZ-FE-01', 'Адаптивная вёрстка до 320px'),
]

const TICKET = {
  id: 42,
  key: 'UL-42',
  branch_name: 'feat/UL-42-chat',
  title: 'Chat',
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
  tz_refs: [] as string[],
  tz_items: [] as { code: string; section: string; text: string; status: string }[],
}

const withLinks = (codes: string[]) => ({
  ...TICKET,
  tz_refs: codes,
  tz_items: codes.map((code) => {
    const row = ITEMS.find((i) => i.code === code) ?? tzRow(code, `Текст ${code}`)
    return { code, section: row.section, text: row.text, status: row.status }
  }),
})

// A second reader of the cached ticket mounting later, as a page part does.
const AlsoReads = () => {
  useGetTicketQuery(42)
  return null
}

// The page's wiring: the card gets the cached ticket, which the PATCH answer replaces. Rename
// stands in for the ticket sidebar, which PATCHes the same ticket through its own mutation.
// Reload is a focus refetch; Mount another reader adds a subscriber to the cached ticket.
const Host = () => {
  const { currentData, refetch } = useGetTicketQuery(42)
  const [patch] = usePatchTicketMutation()
  const [second, setSecond] = useState(false)
  return currentData ? (
    <>
      <button type="button" onClick={() => void patch({ id: 42, patch: { title: 'Renamed' } })}>
        Rename
      </button>
      <button type="button" onClick={() => void refetch()}>
        Reload
      </button>
      <button type="button" onClick={() => setSecond(true)}>
        Mount another reader
      </button>
      {second && <AlsoReads />}
      <EditTicketTz ticket={currentData} />
    </>
  ) : null
}

const renderCard = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 2,
      username: 'member',
      name: 'Max',
      role: 'member',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <Host />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const picker = () => screen.getByRole('combobox', { name: 'Link a ТЗ item' })

const optionTexts = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)

const openPicker = async () => {
  await waitFor(() => expect(picker()).not.toBeDisabled())
  fireEvent.mouseDown(picker())
  await waitFor(() =>
    expect(document.querySelectorAll('.ant-select-item-option').length).toBeGreaterThan(0),
  )
}

const pick = async (code: string) => {
  await openPicker()
  let option: Element | undefined
  await waitFor(() => {
    option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
      o.textContent?.startsWith(`${code} · `),
    )
    expect(option).toBeDefined()
  })
  fireEvent.click(option as HTMLElement)
}

describe('EditTicketTz: linking (D-10, D-14, U17-U20, Contract 6)', () => {
  const fetchMock = vi.fn()
  let server: ReturnType<typeof withLinks>
  let patches: unknown[]
  let ticketGets: number
  // While true, every GET /tickets/42 and every title PATCH waits until its release is called;
  // each answers what the server held when the request arrived, as a slow link would.
  let holdGets: boolean
  // While true, a held GET reads the server when it is released (it reached the server late).
  let readOnRelease: boolean
  let holdRenames: boolean
  let getReleases: (() => void)[]
  let renameReleases: (() => void)[]
  // A teammate's write that lands on the server after the next PATCH commits, before the read
  // that follows it.
  let teammateAfterPatch: ((s: ReturnType<typeof withLinks>) => ReturnType<typeof withLinks>) | null

  const held = (releases: (() => void)[]) =>
    new Promise<void>((r) => {
      releases.push(r)
    })

  beforeEach(() => {
    server = withLinks([])
    patches = []
    ticketGets = 0
    holdGets = false
    readOnRelease = false
    holdRenames = false
    getReleases = []
    renameReleases = []
    teammateAfterPatch = null
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const url = new URL(urlOf(input))
      const path = url.pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        const body = (await req.json()) as { tz_refs?: string[]; title?: string }
        patches.push(body)
        if (body.tz_refs) server = { ...withLinks(body.tz_refs), title: server.title }
        if (body.title) server = { ...server, title: body.title }
        const answer = server
        if (teammateAfterPatch) {
          server = teammateAfterPatch(server)
          teammateAfterPatch = null
        }
        if (body.title && holdRenames) await held(renameReleases)
        return json(200, answer)
      }
      if (path === '/tickets/42') {
        ticketGets += 1
        const answer = server
        if (holdGets) await held(getReleases)
        return json(200, readOnRelease ? server : answer)
      }
      if (path === '/tz/items') return json(200, { items: ITEMS })
      return json(200, [])
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    getReleases.forEach((r) => r())
    renameReleases.forEach((r) => r())
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const linked = () =>
    within(screen.getByRole('list', { name: 'Linked ТЗ items' }))
      .getAllByRole('link')
      .map((a) => a.textContent)

  it('shows the ТЗ card with no count and the no-links line on a ticket with no links', async () => {
    renderCard()
    expect(await screen.findByText('No ТЗ items linked yet.')).toBeInTheDocument()
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('ТЗ')
    expect(screen.queryByRole('link', { name: 'View all on the ТЗ page' })).not.toBeInTheDocument()
  })

  it('lists every item grouped by section, code · text, with the full text as the title', async () => {
    renderCard()
    await openPicker()
    expect(optionTexts()).toEqual([
      'TZ-CHAT-03 · Создание каналов и личных сообщений',
      'TZ-CHAT-04 · Поиск по сообщениям',
      'TZ-FE-01 · Адаптивная вёрстка до 320px',
    ])
    const groups = Array.from(document.querySelectorAll('.ant-select-item-group')).map(
      (g) => g.textContent,
    )
    expect(groups).toEqual(['CHAT · Чат', 'FE · Фронтенд'])
    const option = Array.from(document.querySelectorAll('.ant-select-item-option')).find((o) =>
      o.textContent?.startsWith('TZ-FE-01'),
    )
    expect(option?.querySelector('[lang="ru"]')).toHaveAttribute(
      'title',
      'Адаптивная вёрстка до 320px',
    )
  })

  it('a pick PATCHes the whole list and the row appears from the answer, with no toast', async () => {
    renderCard()
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-03'] }]))
    const list = await screen.findByRole('list', { name: 'Linked ТЗ items' })
    expect(within(list).getByRole('link', { name: 'TZ-CHAT-03' })).toHaveAttribute(
      'href',
      '/tz?item=TZ-CHAT-03',
    )
    expect(within(list).getByText('Создание каналов и личных сообщений')).toHaveAttribute('lang', 'ru')
    expect(within(list).getByText('Not started')).toBeInTheDocument()
    expect(screen.queryByText('No ТЗ items linked yet.')).not.toBeInTheDocument()
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('ТЗ1')
    expect(screen.getByRole('link', { name: 'View all on the ТЗ page' })).toHaveAttribute(
      'href',
      '/tz',
    )
    expect(document.querySelector('.ant-message-notice')).toBeNull()
  })

  it("keeps the PATCH's own refetch when it read a teammate's change made after the PATCH (R2 WR-01)", async () => {
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    const gets = ticketGets
    // A teammate links TZ-CHAT-04 over MCP right after this PATCH commits.
    teammateAfterPatch = (s) => ({
      ...withLinks([...s.tz_refs, 'TZ-CHAT-04']),
      title: s.title,
    })
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-03'] }]))
    // The refetch the PATCH starts reads both links, and the card keeps them: the PATCH answer
    // (one link) arrived before that read started, so it is older and does not go back.
    await waitFor(() => expect(ticketGets).toBe(gets + 1))
    await waitFor(() => expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-CHAT-04']))
    await act(async () => {})
    expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-CHAT-04'])
    expect(ticketGets).toBe(gets + 1)
    // So the next pick sends the teammate's link along instead of undoing it.
    await pick('TZ-FE-01')
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-CHAT-04', 'TZ-FE-01'] })
  })

  it("reads the ticket again after giving the answer back to a read that may hold a teammate's change (R3 WR-01)", async () => {
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    await waitFor(() => expect(picker()).not.toBeDisabled())
    const gets = ticketGets
    // A focus refetch is in flight; it reaches the server only after the PATCH and the teammate.
    holdGets = true
    readOnRelease = true
    fireEvent.click(screen.getByRole('button', { name: 'Reload' }))
    await waitFor(() => expect(getReleases).toHaveLength(1))
    // Another part of the page subscribes to the cached ticket meanwhile. Its thunk is refused
    // (the read is pending) and lowers RTK's pending counter, so the PATCH below flushes its
    // invalidation at once, and the refetch of the ticket is refused too.
    fireEvent.click(screen.getByRole('button', { name: 'Mount another reader' }))
    teammateAfterPatch = (s) => ({ ...withLinks([...s.tz_refs, 'TZ-CHAT-04']), title: s.title })
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-CHAT-03'] }]))
    await waitFor(() => expect(linked()).toEqual(['TZ-CHAT-03']))
    expect(ticketGets).toBe(gets + 1)
    // The read lands with both links; the answer (one link) goes back over it, and the card
    // reads the ticket once more: it ends on the server's list.
    holdGets = false
    getReleases[0]()
    await waitFor(() => expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-CHAT-04']))
    expect(ticketGets).toBe(gets + 2)
    // One fresh read, no more: that read started after the answer, so it starts nothing.
    await act(async () => {})
    expect(ticketGets).toBe(gets + 2)
    expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-CHAT-04'])
    await pick('TZ-FE-01')
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-CHAT-04', 'TZ-FE-01'] })
  })

  it('a quick second pick, then a stale ticket refetch landing, then a third pick keeps all three (T-05.3-30)', async () => {
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    holdGets = true
    const getsBefore = ticketGets
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toHaveLength(1))
    // GET1 (the PATCH's refetch) is in flight; it read the server while it held only TZ-CHAT-03.
    await waitFor(() => expect(ticketGets).toBe(getsBefore + 1))
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })
    await pick('TZ-FE-01')
    await waitFor(() => expect(patches).toHaveLength(2))
    expect(patches[1]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-FE-01'] })
    await screen.findByRole('link', { name: 'TZ-FE-01' })

    // GET1 lands with the list from before the second PATCH. The answer of that PATCH stays,
    // and the delayed invalidation starts GET2 (held too).
    getReleases[0]()
    await waitFor(() => expect(ticketGets).toBe(getsBefore + 2))
    await act(async () => {})
    expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-FE-01'])

    // A third edit in that window builds on the second answer, not on GET1's stale list.
    await pick('TZ-CHAT-04')
    await waitFor(() => expect(patches).toHaveLength(3))
    expect(patches[2]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-FE-01', 'TZ-CHAT-04'] })

    // GET2 (read before the third PATCH) lands too, then the server's ticket: settled on all three.
    holdGets = false
    getReleases.forEach((r) => r())
    await waitFor(() => expect(ticketGets).toBe(getsBefore + 3))
    await waitFor(() => expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-FE-01', 'TZ-CHAT-04']))
    await act(async () => {})
    expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-FE-01', 'TZ-CHAT-04'])
    expect(server.tz_refs).toEqual(['TZ-CHAT-03', 'TZ-FE-01', 'TZ-CHAT-04'])
  })

  it('an older sidebar PATCH answering after the ТЗ PATCH does not take the new link away', async () => {
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    holdRenames = true
    // The sidebar's PATCH reaches the server first (no links yet); its answer is slow.
    fireEvent.click(screen.getByRole('button', { name: 'Rename' }))
    await waitFor(() => expect(renameReleases).toHaveLength(1))
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(patches).toHaveLength(2))
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })

    // Its answer lands last, carrying the list from before the link; the refetch it lets go is
    // held, so only that answer could change the card now.
    holdGets = true
    const gets = ticketGets
    renameReleases[0]()
    await waitFor(() => expect(ticketGets).toBe(gets + 1))
    await act(async () => {})
    expect(linked()).toEqual(['TZ-CHAT-03'])
    await pick('TZ-FE-01')
    await waitFor(() => expect(patches).toHaveLength(3))
    expect(patches[2]).toEqual({ tz_refs: ['TZ-CHAT-03', 'TZ-FE-01'] })
    holdGets = false
    getReleases.forEach((r) => r())
    await waitFor(() => expect(ticketGets).toBe(gets + 2))
    await waitFor(() => expect(linked()).toEqual(['TZ-CHAT-03', 'TZ-FE-01']))
    expect(server.title).toBe('Renamed')
  })

  it('leaves the linked items out of the picker', async () => {
    server = withLinks(['TZ-CHAT-03'])
    renderCard()
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })
    await openPicker()
    expect(optionTexts()).toEqual([
      'TZ-CHAT-04 · Поиск по сообщениям',
      'TZ-FE-01 · Адаптивная вёрстка до 320px',
    ])
  })
})

type Answer = Response | Promise<Response>

describe('EditTicketTz: unlink, the cap, every state and every failure (D-10, D-14)', () => {
  const fetchMock = vi.fn()
  let server: ReturnType<typeof withLinks>
  let patches: { tz_refs: string[] }[]
  let ticketGets: number
  let itemGets: number
  // What the next PATCH and GET /tz/items answer; null = the default behaviour.
  let patchAnswer: ((body: { tz_refs: string[] }) => Answer) | null
  let itemsAnswer: (() => Answer) | null

  beforeEach(() => {
    server = withLinks([])
    patches = []
    ticketGets = 0
    itemGets = 0
    patchAnswer = null
    itemsAnswer = null
    fetchMock.mockReset()
    fetchMock.mockImplementation(async (input: unknown) => {
      const req = input as Request
      const path = new URL(urlOf(input)).pathname.replace(/^\/api\/v1/, '')
      if (req.method === 'PATCH' && path === '/tickets/42') {
        const body = (await req.json()) as { tz_refs: string[] }
        patches.push(body)
        if (patchAnswer) return patchAnswer(body)
        server = withLinks(body.tz_refs)
        return json(200, server)
      }
      if (path === '/tickets/42') {
        ticketGets += 1
        return json(200, server)
      }
      if (path === '/tz/items') {
        itemGets += 1
        return itemsAnswer ? itemsAnswer() : json(200, { items: ITEMS })
      }
      return json(200, [])
    })
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const toasts = () =>
    Array.from(document.querySelectorAll('.ant-message-notice')).map((n) => n.textContent)

  it('unlinks one item: the whole list without it, with no confirm and no toast', async () => {
    server = withLinks(['TZ-CHAT-03', 'TZ-FE-01'])
    renderCard()
    const unlink = await screen.findByRole('button', { name: 'Unlink TZ-CHAT-03' })
    expect(unlink).toHaveAttribute('title', 'Unlink TZ-CHAT-03')
    fireEvent.click(unlink)
    await waitFor(() => expect(patches).toEqual([{ tz_refs: ['TZ-FE-01'] }]))
    await waitFor(() =>
      expect(screen.queryByRole('link', { name: 'TZ-CHAT-03' })).not.toBeInTheDocument(),
    )
    expect(screen.getByRole('link', { name: 'TZ-FE-01' })).toBeInTheDocument()
    expect(document.querySelector('.ant-modal')).toBeNull()
    expect(toasts()).toEqual([])
  })

  it('unlinking the last item sends [] and shows the no-links line', async () => {
    server = withLinks(['TZ-CHAT-03'])
    renderCard()
    fireEvent.click(await screen.findByRole('button', { name: 'Unlink TZ-CHAT-03' }))
    await waitFor(() => expect(patches).toEqual([{ tz_refs: [] }]))
    expect(await screen.findByText('No ТЗ items linked yet.')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'View all on the ТЗ page' })).not.toBeInTheDocument()
  })

  it('at 30 links the picker is disabled and says why', async () => {
    const codes = Array.from({ length: 30 }, (_, i) => `TZ-BE-${String(i + 1).padStart(2, '0')}`)
    server = withLinks(codes)
    renderCard()
    expect(await screen.findByText('A ticket can link up to 30 ТЗ items.')).toBeInTheDocument()
    await waitFor(() => expect(itemGets).toBeGreaterThan(0))
    await waitFor(() => expect(picker()).toBeDisabled())
    expect(document.querySelector('.ant-card-head-title')?.textContent).toBe('ТЗ30')
  })

  it('under 30 links there is no cap line', async () => {
    server = withLinks(['TZ-CHAT-03'])
    renderCard()
    await screen.findByRole('link', { name: 'TZ-CHAT-03' })
    await waitFor(() => expect(picker()).not.toBeDisabled())
    expect(screen.queryByText('A ticket can link up to 30 ТЗ items.')).not.toBeInTheDocument()
  })

  it('while the options load the picker is loading and disabled, and the rows render', async () => {
    server = withLinks(['TZ-CHAT-03'])
    itemsAnswer = () => new Promise<Response>(() => {})
    renderCard()
    expect(await screen.findByRole('link', { name: 'TZ-CHAT-03' })).toBeInTheDocument()
    expect(screen.getByText('Создание каналов и личных сообщений')).toBeInTheDocument()
    expect(picker()).toBeDisabled()
    expect(picker().closest('.ant-select')).toHaveClass('ant-select-loading')
  })

  it('when the options fail the picker is disabled and Reload ТЗ items refetches them', async () => {
    server = withLinks(['TZ-CHAT-03'])
    itemsAnswer = () => json(500, { detail: 'boom' })
    renderCard()
    const reload = await screen.findByRole('button', { name: 'Reload ТЗ items' })
    expect(picker()).toBeDisabled()
    expect(screen.getByText("Couldn't load ТЗ items")).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'TZ-CHAT-03' })).toBeInTheDocument()
    const before = itemGets
    itemsAnswer = null
    fireEvent.click(reload)
    await waitFor(() => expect(itemGets).toBeGreaterThan(before))
    await waitFor(() => expect(picker()).not.toBeDisabled())
    expect(screen.queryByRole('button', { name: 'Reload ТЗ items' })).not.toBeInTheDocument()
  })

  it('before any ТЗ import the card says so and has no picker', async () => {
    itemsAnswer = () => json(200, { items: [] })
    renderCard()
    expect(
      await screen.findByText('No ТЗ items yet. Your lead imports them on the ТЗ page.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Link a ТЗ item' })).not.toBeInTheDocument()
  })

  it('while a PATCH runs the picker and every unlink button are disabled, the picker loading', async () => {
    server = withLinks(['TZ-CHAT-03', 'TZ-FE-01'])
    patchAnswer = () => new Promise<Response>(() => {})
    renderCard()
    fireEvent.click(await screen.findByRole('button', { name: 'Unlink TZ-CHAT-03' }))
    await waitFor(() => expect(patches).toHaveLength(1))
    await waitFor(() => expect(picker()).toBeDisabled())
    expect(picker().closest('.ant-select')).toHaveClass('ant-select-loading')
    expect(screen.getByRole('button', { name: 'Unlink TZ-CHAT-03' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Unlink TZ-FE-01' })).toBeDisabled()
  })

  it('a second change landing before the controls re-render as disabled sends nothing (UAT 7)', async () => {
    server = withLinks(['TZ-CHAT-03', 'TZ-FE-01'])
    patchAnswer = () => new Promise<Response>(() => {})
    renderCard()
    const first = await screen.findByRole('button', { name: 'Unlink TZ-CHAT-03' })
    const second = screen.getByRole('button', { name: 'Unlink TZ-FE-01' })
    // Both clicks in one batch: React has not re-rendered `saving` yet, as with a click on the
    // closing dropdown. The second list would be built without the first change.
    act(() => {
      first.click()
      second.click()
    })
    await waitFor(() => expect(patches).toHaveLength(1))
    await new Promise((r) => setTimeout(r, 0))
    expect(patches).toEqual([{ tz_refs: ['TZ-FE-01'] }])
  })

  it('unknown_tz_items toasts its line and the codes, then the ticket refetches', async () => {
    patchAnswer = () =>
      json(422, { detail: 'x', code: 'unknown_tz_items', codes: ['TZ-ZZ-01'] })
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    const gets = ticketGets
    await pick('TZ-CHAT-03')
    await waitFor(() =>
      expect(toasts()).toEqual([
        "Some of these ТЗ items aren't in the tracker. Reload the page and try again. TZ-ZZ-01",
      ]),
    )
    await waitFor(() => expect(ticketGets).toBeGreaterThan(gets))
    expect(screen.getByText('No ТЗ items linked yet.')).toBeInTheDocument()
  })

  it('unknown_tz_items with malformed codes toasts the line alone', async () => {
    patchAnswer = () =>
      json(422, { detail: 'x', code: 'unknown_tz_items', codes: [1, '<b>x</b>'] })
    renderCard()
    await pick('TZ-CHAT-03')
    await waitFor(() =>
      expect(toasts()).toEqual([
        "Some of these ТЗ items aren't in the tracker. Reload the page and try again.",
      ]),
    )
  })

  it.each([
    ['invalid_tz_refs', 422, 'A ticket can link up to 30 ТЗ items.'],
    ['invalid_tz_code', 422, 'ТЗ codes look like TZ-CHAT-03.'],
    [undefined, 500, 'Update failed'],
  ])('a %s failure toasts its line and refetches the ticket', async (code, status, line) => {
    patchAnswer = () => json(status, code ? { detail: 'x', code } : { detail: 'boom' })
    renderCard()
    await screen.findByText('No ТЗ items linked yet.')
    const gets = ticketGets
    await pick('TZ-CHAT-03')
    await waitFor(() => expect(toasts()).toEqual([line]))
    await waitFor(() => expect(ticketGets).toBeGreaterThan(gets))
  })

  it('renders markup in item texts, labels and error codes as text (T-05.3-28)', async () => {
    const markup = '<img src=x onerror=alert(1)>'
    server = withLinks([])
    server = {
      ...server,
      tz_refs: ['TZ-CHAT-09'],
      tz_items: [{ code: 'TZ-CHAT-09', section: 'CHAT', text: markup, status: 'NOT_STARTED' }],
    }
    itemsAnswer = () => json(200, { items: [...ITEMS, tzRow('TZ-FE-02', markup)] })
    patchAnswer = () => json(422, { detail: 'x', code: 'unknown_tz_items', codes: [markup] })
    renderCard()
    const list = await screen.findByRole('list', { name: 'Linked ТЗ items' })
    expect(within(list).getByText(markup)).toBeInTheDocument()
    await openPicker()
    await waitFor(() => expect(optionTexts()).toContain(`TZ-FE-02 · ${markup}`))
    await pick('TZ-FE-02')
    await waitFor(() => expect(toasts()[0]).toContain(markup))
    expect(document.querySelector('img')).toBeNull()
  })
})
