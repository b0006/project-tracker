import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTzOverviewQuery, type TzImportReport } from '@/entities/TzItem'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ImportTzButton } from './index'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

/**
 * Lets every pending request, state update and render land before a "nothing" check. Five `act`
 * passes settle React and the RTK Query → fetch mock promise chain (microtasks only); the last
 * pass waits one timer turn too, for work AntD or rc-motion schedules with `setTimeout`.
 */
const flush = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => {})
  await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)))
}

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.trunc(Date.now() / 1000) + 3600 })}.sig`
}

// The real file's first preview after the roadmap import (05.3-05): 191 items to create, 283
// links on 110 tickets.
const report = (over: Partial<TzImportReport> = {}): TzImportReport => ({
  applied: false,
  items: { create: 191, unchanged: 0, differs: 0 },
  item_rows: [],
  links: { add: 283, already: 0, skipped_removed: 0 },
  link_skips: [],
  tickets_touched: 110,
  warnings: [],
  ...over,
})

const APPLIED = report({ applied: true })

const DOCUMENT = {
  tz_requirements: [{ id: 'TZ-CHAT-03', section: 'CHAT', text: 'Отправка сообщений' }],
}

// A File whose `text()` and `size` are under the test's control (jsdom's Blob may lack text()).
const fileOf = (name: string, content: string, size?: number) => {
  const file = new File([content], name, { type: 'application/json' })
  Object.defineProperty(file, 'text', {
    value: () => Promise.resolve(content),
    configurable: true,
    writable: true,
  })
  if (size !== undefined) Object.defineProperty(file, 'size', { value: size })
  return file
}

type Reply = { status: number; body: unknown } | 'pending'

const fetchMock = vi.fn()
const posts: { document: unknown; apply: boolean }[] = []
/** Every GET /tz the overview probe made. */
let overviewGets = 0
let pendingResolve: ((r: Response) => void) | null = null

beforeEach(() => {
  fetchMock.mockReset()
  posts.length = 0
  overviewGets = 0
  pendingResolve = null
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

/** Holds a GET /tz subscription, as the ТЗ page does, so an invalidation shows as a refetch. */
const OverviewProbe = () => {
  useGetTzOverviewQuery({ scope: 'required' })
  return null
}

const OVERVIEW = {
  scope: 'required',
  overall: {
    total: 0,
    by_status: { NOT_STARTED: 0, IN_PROGRESS: 0, DONE: 0, DROPPED: 0 },
    dropped: 0,
    linked: 0,
    done_pct: 0,
    linked_pct: 0,
  },
  sections: [],
  uncovered: [],
  differs_count: 0,
}

// `replies` answer POST /tz/import in turn; the last one repeats.
const renderImport = (replies: Reply[] = [{ status: 200, body: report() }]) => {
  const queue = [...replies]
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'lena',
      name: 'Lena',
      role: 'lead',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    if (path === '/tz/import' && req.method === 'POST') {
      posts.push(await req.clone().json())
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') {
        return new Promise<Response>((resolve) => {
          pendingResolve = resolve
        })
      }
      return json(reply.status, reply.body)
    }
    if (path === '/tz' && req.method === 'GET') {
      overviewGets += 1
      return json(200, OVERVIEW)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <OverviewProbe />
          <ImportTzButton />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const openModal = async () => {
  fireEvent.click(screen.getByRole('button', { name: /Import ТЗ/ }))
  return screen.findByRole('dialog')
}

// A closed AntD Modal stays in the DOM while its leave motion runs (it never ends in jsdom).
const modalClosed = () => {
  const dialog = screen.queryByRole('dialog')
  if (dialog === null) return true
  const modal = dialog.closest('.ant-modal')
  const wrap = dialog.closest('.ant-modal-wrap') as HTMLElement | null
  return modal?.classList.contains('ant-zoom-leave') === true || wrap?.style.display === 'none'
}

const pick = (dialog: HTMLElement, file: File) => {
  const input = dialog.querySelector('input[type="file"]') as HTMLInputElement
  fireEvent.change(input, { target: { files: [file] } })
}

const pickValid = async (dialog: HTMLElement, name = 'slack-analog-roadmap.json') => {
  pick(dialog, fileOf(name, JSON.stringify(DOCUMENT)))
  await within(dialog).findByText('Preview')
}

// A summary line by its full text (the numbers are separate bold elements inside it).
const line = (text: string) =>
  screen.queryByText(
    (_, el) => el?.getAttribute('data-part') === 'summary-line' && el.textContent === text,
  )

describe('ImportTz: tracer, the lead previews and applies the ТЗ', () => {
  it('Import ТЗ → pick → preview (apply: false) → Apply import (apply: true) → ТЗ imported → Back to ТЗ', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 200, body: APPLIED },
    ])
    await waitFor(() => expect(overviewGets).toBe(1))
    const dialog = await openModal()
    await pickValid(dialog)
    expect(posts).toEqual([{ document: DOCUMENT, apply: false }])
    expect(line('Items: 191 to create')).not.toBeNull()
    expect(line('Links: 283 to add')).not.toBeNull()
    expect(line('Tickets: 110 get links')).not.toBeNull()
    // A preview writes nothing, so nothing is refetched.
    await flush()
    expect(overviewGets).toBe(1)

    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    expect(posts).toEqual([
      { document: DOCUMENT, apply: false },
      { document: DOCUMENT, apply: true },
    ])
    expect(
      within(dialog).getByText('Created 191 items and 283 links on 110 tickets.'),
    ).toBeInTheDocument()
    // The applied import changed items and links: the overview refetches without a reload.
    await waitFor(() => expect(overviewGets).toBe(2))
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Back to ТЗ' }))
    await waitFor(() => expect(modalClosed()).toBe(true))
  })
})

describe('ImportTz: the file pick', () => {
  it('opens the Modal with the step-1 copy and the Dragger', async () => {
    renderImport()
    const dialog = await openModal()
    expect(within(dialog).getByText('Import ТЗ')).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'Load the ТЗ items from the roadmap file, like slack-analog-roadmap.json, and link them to the tickets the roadmap import created. Nothing changes until you apply. Items that already exist are never overwritten, and a link someone removed is never put back.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Choose a roadmap file')).toBeInTheDocument()
    expect(
      within(dialog).getByText('Click or drop a .json file here, up to 2 MB.'),
    ).toBeInTheDocument()
    const input = dialog.querySelector('input[type="file"]') as HTMLInputElement
    expect(input.accept).toBe('.json,application/json')
    expect(input.multiple).toBe(false)
    expect(within(dialog).getByRole('button', { name: 'Cancel import' })).toBeInTheDocument()
    expect(posts).toHaveLength(0)
  })

  it('previews a picked file at once and shows Checking while it waits', async () => {
    renderImport(['pending'])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    expect(
      await within(dialog).findByText('Checking slack-analog-roadmap.json…'),
    ).toBeInTheDocument()
    expect(dialog.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
    await waitFor(() => expect(posts).toEqual([{ document: DOCUMENT, apply: false }]))
    // Nothing from the file reaches the upload list: it is read in the browser only.
    expect(dialog.querySelector('.ant-upload-list-item')).toBeNull()
  })
})

describe('ImportTz: the preview', () => {
  it('shows the filename, the bold numbers, the rule line and the footer', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(within(dialog).getByText('slack-analog-roadmap.json')).toBeInTheDocument()
    expect(within(dialog).getByText('191').closest('strong')).not.toBeNull()
    expect(within(dialog).queryByText(/unchanged|already there/)).toBeNull()
    expect(
      within(dialog).getByText(
        'Existing items keep their status and text. New items start as Not started. Links come from the tickets the roadmap import created, and a link someone removed stays removed. Nobody is notified.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeEnabled()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
    expect(within(dialog).getByRole('button', { name: 'Cancel import' })).toBeEnabled()
  })

  it('shows every part of a mixed run, a line with nothing reading nothing new', async () => {
    renderImport([
      {
        status: 200,
        body: report({
          items: { create: 2, unchanged: 187, differs: 2 },
          links: { add: 0, already: 283, skipped_removed: 0 },
          tickets_touched: 0,
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(line('Items: 2 to create · 187 unchanged · 2 differ (kept as they are)')).not.toBeNull()
    expect(line('Links: 283 already there')).not.toBeNull()
    expect(line('Tickets: nothing new')).not.toBeNull()
  })

  it('uses singular words for one', async () => {
    renderImport([
      {
        status: 200,
        body: report({
          items: { create: 0, unchanged: 190, differs: 1 },
          links: { add: 1, already: 0, skipped_removed: 0 },
          tickets_touched: 1,
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(line('Items: 190 unchanged · 1 differs (kept as it is)')).not.toBeNull()
    expect(line('Tickets: 1 gets links')).not.toBeNull()
  })
})

describe('ImportTz: apply and the result', () => {
  it('uses singular words in the result', async () => {
    renderImport([
      { status: 200, body: report() },
      {
        status: 200,
        body: report({
          applied: true,
          items: { create: 1, unchanged: 0, differs: 0 },
          links: { add: 1, already: 0, skipped_removed: 0 },
          tickets_touched: 1,
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(
      await within(dialog).findByText('Created 1 item and 1 link on 1 ticket.'),
    ).toBeInTheDocument()
  })

  it('locks the Modal while applying: no ✕, Esc does nothing, the other buttons disabled', async () => {
    renderImport([{ status: 200, body: report() }, 'pending'])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    await waitFor(() => expect(posts).toHaveLength(2))
    expect(within(dialog).getByRole('button', { name: /Apply import/ })).toHaveClass(
      'ant-btn-loading',
    )
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: 'Cancel import' })).toBeDisabled()
    expect(document.querySelector('.ant-modal-close')).toBeNull()
    fireEvent.keyDown(dialog, { key: 'Escape', code: 'Escape', keyCode: 27 })
    await flush()
    expect(modalClosed()).toBe(false)
    pendingResolve?.(json(200, APPLIED))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
  })
})

describe('ImportTz: client checks (no request)', () => {
  it('refuses a file over 2 MB before reading it', async () => {
    renderImport()
    const dialog = await openModal()
    const big = fileOf('big.json', JSON.stringify(DOCUMENT), 3 * 1024 * 1024)
    const text = vi.spyOn(big, 'text')
    pick(dialog, big)
    expect(
      await within(dialog).findByText('This file is larger than 2 MB. Pick the roadmap .json file.'),
    ).toBeInTheDocument()
    expect(dialog.querySelector('.ant-alert-error')).not.toBeNull()
    expect(text).not.toHaveBeenCalled()
    expect(posts).toHaveLength(0)
    expect(within(dialog).getByText('Choose a roadmap file')).toBeInTheDocument()
  })

  it('accepts a file of exactly 2 MB', async () => {
    renderImport()
    const dialog = await openModal()
    pick(dialog, fileOf('edge.json', JSON.stringify(DOCUMENT), 2_097_152))
    await within(dialog).findByText('Preview')
    expect(posts).toHaveLength(1)
  })

  it.each([
    ['text that is not JSON', 'not json'],
    ['a JSON array', '[1, 2]'],
    ['a JSON string', '"tz"'],
    ['JSON null', 'null'],
  ])('refuses %s', async (_name, content) => {
    renderImport()
    const dialog = await openModal()
    pick(dialog, fileOf('bad.json', content))
    expect(
      await within(dialog).findByText("This file isn't valid JSON. Pick the roadmap .json file."),
    ).toBeInTheDocument()
    expect(posts).toHaveLength(0)
  })

  it('clears the file error once a good file is picked', async () => {
    renderImport()
    const dialog = await openModal()
    pick(dialog, fileOf('bad.json', 'not json'))
    await within(dialog).findByText("This file isn't valid JSON. Pick the roadmap .json file.")
    await pickValid(dialog)
    expect(within(dialog).queryByText(/isn't valid JSON/)).toBeNull()
  })
})

describe('ImportTz: starting over', () => {
  it('Choose another file returns to the picker with the preview cleared', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Choose another file' }))
    expect(await within(dialog).findByText('Choose a roadmap file')).toBeInTheDocument()
    expect(within(dialog).queryByText('Preview')).toBeNull()
    expect(line('Items: 191 to create')).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
  })

  it('closing at the preview discards it', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel import' }))
    await waitFor(() => expect(modalClosed()).toBe(true))
    const again = await openModal()
    expect(within(again).getByText('Choose a roadmap file')).toBeInTheDocument()
    expect(within(again).queryByText('Preview')).toBeNull()
    expect(posts).toHaveLength(1)
  })

  it('ignores a preview that answers after the lead closed the Modal', async () => {
    renderImport(['pending'])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    await waitFor(() => expect(posts).toHaveLength(1))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel import' }))
    await waitFor(() => expect(modalClosed()).toBe(true))
    pendingResolve?.(json(200, report()))
    const again = await openModal()
    await flush()
    expect(within(again).getByText('Choose a roadmap file')).toBeInTheDocument()
    expect(within(again).queryByText('Preview')).toBeNull()
  })
})
