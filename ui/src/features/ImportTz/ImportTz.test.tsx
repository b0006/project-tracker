import { configureStore } from '@reduxjs/toolkit'
import { useState } from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useGetTzOverviewQuery, type TzImportReport } from '@/entities/TzItem'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ImportTzButton, ImportTzModal } from './index'

// The dialog, its preview and its result read the language context; English keeps the assertions.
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

/** The ТЗ page's wiring: one dialog, opened by the button. */
const ImportHost = () => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <ImportTzButton onOpen={() => setOpen(true)} />
      <ImportTzModal open={open} onClose={() => setOpen(false)} />
    </>
  )
}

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
          <ImportHost />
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

// A second preview of an applied file (D-11): every item unchanged, every link already there.
const SECOND_RUN = report({
  items: { create: 0, unchanged: 191, differs: 0 },
  links: { add: 0, already: 283, skipped_removed: 0 },
  tickets_touched: 0,
})

describe('ImportTz: re-runs and removed links', () => {
  it('says nothing new on a second run and disables Apply import', async () => {
    renderImport([{ status: 200, body: SECOND_RUN }])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      within(dialog).getByText(
        'Everything in this file is already in the tracker. Applying would change nothing.',
      ),
    ).toBeInTheDocument()
    expect(dialog.querySelector('.ant-alert-info')).not.toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeDisabled()
    expect(line('Items: 191 unchanged')).not.toBeNull()
    expect(line('Links: 283 already there')).not.toBeNull()
    expect(line('Tickets: nothing new')).not.toBeNull()
  })

  it('names the removed links in the nothing-new line when some were skipped', async () => {
    renderImport([
      {
        status: 200,
        body: {
          ...SECOND_RUN,
          links: { add: 0, already: 282, skipped_removed: 1 },
          link_skips: [{ ticket_key: 'UL-12', code: 'TZ-CHAT-03' }],
        },
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      within(dialog).getByText(
        'Applying this file would change nothing: everything in it is already in the tracker or was removed there.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).queryByText(/^Everything in this file/)).toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeDisabled()
  })

  it('shows no nothing-new line when something would be created', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(dialog.querySelector('.ant-alert-info')).toBeNull()
  })

  it('details the items that differ and the links skipped as removed', async () => {
    renderImport([
      {
        status: 200,
        body: report({
          items: { create: 190, unchanged: 0, differs: 1 },
          item_rows: [
            { code: 'TZ-CHAT-01', action: 'create', fields: [] },
            { code: 'TZ-CHAT-02', action: 'differs', fields: ['text', 'spec_line', 'weight'] },
          ],
          links: { add: 282, already: 0, skipped_removed: 1 },
          link_skips: [{ ticket_key: 'UL-12', code: 'TZ-CHAT-03' }],
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      line('Links: 282 to add · 1 removed in the tracker, skipped'),
    ).not.toBeNull()
    fireEvent.click(within(dialog).getByText('Items that differ (1)'))
    const code = await within(dialog).findByText('TZ-CHAT-02')
    expect(code.closest('code')).not.toBeNull()
    // The file's field names as words; an unknown one as sent.
    expect(within(dialog).getByText('Differs in: text, spec line, weight')).toBeInTheDocument()
    expect(within(dialog).getByText("The tracker's version stays.")).toBeInTheDocument()
    expect(within(dialog).queryByText('TZ-CHAT-01')).toBeNull()
    fireEvent.click(within(dialog).getByText('Links skipped (1)'))
    expect(await within(dialog).findByText('UL-12 · TZ-CHAT-03')).toBeInTheDocument()
    expect(
      within(dialog).getByText("Removed in the tracker, so it isn't added again."),
    ).toBeInTheDocument()
  })

  it('shows no details panels when nothing differs and no link was skipped', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(within(dialog).queryByText(/Items that differ/)).toBeNull()
    expect(within(dialog).queryByText(/Links skipped/)).toBeNull()
  })
})

describe('ImportTz: warnings', () => {
  it('lists the first 20 warnings and counts the rest', async () => {
    const warnings = Array.from({ length: 25 }, (_, i) => `UL-${i + 1}: no ТЗ item has the code TZ-X-${i}; not linked.`)
    renderImport([{ status: 200, body: report({ warnings }) }])
    const dialog = await openModal()
    await pickValid(dialog)
    const alert = dialog.querySelector('.ant-alert-warning') as HTMLElement
    expect(alert).not.toBeNull()
    expect(within(alert).getByText('25 warnings')).toBeInTheDocument()
    expect(within(alert).getByText(warnings[19])).toBeInTheDocument()
    expect(within(alert).queryByText(warnings[20])).toBeNull()
    expect(within(alert).getByText('…and 5 more.')).toBeInTheDocument()
    expect(within(alert).getByText("Warnings don't stop the import.")).toBeInTheDocument()
    // Warnings don't stop the import.
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeEnabled()
  })

  it('says 1 warning for one and shows no Alert for none', async () => {
    renderImport([{ status: 200, body: report({ warnings: ['UL-4: a ТЗ ref that is not a ТЗ code; skipped.'] }) }])
    const dialog = await openModal()
    await pickValid(dialog)
    const alert = dialog.querySelector('.ant-alert-warning') as HTMLElement
    expect(within(alert).getByText('1 warning')).toBeInTheDocument()
    expect(within(alert).queryByText(/more\.$/)).toBeNull()
  })
})

describe('ImportTz: the result', () => {
  it('names what was kept, skipped and warned about', async () => {
    renderImport([
      { status: 200, body: report() },
      {
        status: 200,
        body: report({
          applied: true,
          items: { create: 189, unchanged: 0, differs: 2 },
          links: { add: 280, already: 0, skipped_removed: 1 },
          warnings: ['a', 'b', 'c'],
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    expect(
      within(dialog).getByText('Created 189 items and 280 links on 110 tickets.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Kept 2 items that differ from the file.')).toBeInTheDocument()
    expect(within(dialog).getByText('Skipped 1 link removed in the tracker.')).toBeInTheDocument()
    expect(
      within(dialog).getByText("3 warnings about codes the ТЗ doesn't have."),
    ).toBeInTheDocument()
  })

  it('shows none of the extra lines when their counts are zero', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 200, body: APPLIED },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    expect(within(dialog).queryByText(/^Kept|^Skipped|about codes|Nothing new/)).toBeNull()
  })

  it('says Nothing new was added when the apply created no item and no link', async () => {
    renderImport([
      { status: 200, body: report({ links: { add: 1, already: 0, skipped_removed: 0 } }) },
      {
        status: 200,
        body: report({
          applied: true,
          items: { create: 0, unchanged: 191, differs: 0 },
          links: { add: 0, already: 283, skipped_removed: 0 },
          tickets_touched: 0,
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('Nothing new was added.')).toBeInTheDocument()
    expect(within(dialog).queryByText(/^Created/)).toBeNull()
  })
})

const problems = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    path: `tz_requirements[${i}].id`,
    message: `Use a ТЗ code like TZ-CHAT-03 (${i})`,
  }))

const invalidFile = (errors: unknown) => ({
  status: 422,
  body: { detail: 'The ТЗ file has problems.', code: 'invalid_tz_file', errors },
})

describe('ImportTz: bad files', () => {
  it('lists the problems of a file that does not match the format, first 50', async () => {
    renderImport([invalidFile(problems(50))])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    expect(await within(dialog).findByText("This file doesn't match the ТЗ format.")).toBeInTheDocument()
    expect(
      within(dialog).getByText('Fix these problems in the file and choose it again.'),
    ).toBeInTheDocument()
    const box = within(dialog).getByRole('region', { name: 'Problems in the file' })
    expect(box).toHaveAttribute('tabindex', '0')
    expect(box.style.maxHeight).toBe('240px')
    expect(box.style.overflow).toBe('auto')
    const path = within(box).getByText('tz_requirements[3].id')
    expect(path.closest('code')).not.toBeNull()
    expect(within(box).getByText('Use a ТЗ code like TZ-CHAT-03 (3)')).toBeInTheDocument()
    expect(within(box).getAllByText(/^tz_requirements\[\d+\]\.id$/)).toHaveLength(50)
    expect(within(dialog).getByText('Showing the first 50 problems.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
    expect(within(dialog).getByRole('button', { name: 'Cancel import' })).toBeEnabled()
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
  })

  // The server refuses a file without the ТЗ list, or with an empty one, as invalid_tz_file with
  // one problem at `tz_requirements` (api-surface WR-02): the dialog lists it, never a preview.
  it.each([
    ['an empty object', {}, 'Field required'],
    [
      'no tz_requirements (another JSON file)',
      { name: 'tracker-ui', version: '1.0.0' },
      'Field required',
    ],
    ['a roadmap file without the ТЗ', { phases: [], backlog: [] }, 'Field required'],
    [
      'an empty tz_requirements',
      { tz_requirements: [] },
      'List should have at least 1 item after validation, not 0',
    ],
  ])('lists the one problem of %s', async (_name, document, message) => {
    renderImport([invalidFile([{ path: 'tz_requirements', message }])])
    const dialog = await openModal()
    pick(dialog, fileOf('package.json', JSON.stringify(document)))
    expect(await within(dialog).findByText("This file doesn't match the ТЗ format.")).toBeInTheDocument()
    expect(posts).toEqual([{ document, apply: false }])
    const box = within(dialog).getByRole('region', { name: 'Problems in the file' })
    expect(within(box).getByText('tz_requirements').closest('code')).not.toBeNull()
    expect(within(box).getByText(message)).toBeInTheDocument()
    expect(within(dialog).queryByText('Preview')).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
  })

  it('shows no first-50 line for a few problems', async () => {
    renderImport([invalidFile(problems(3))])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getAllByText(/^tz_requirements\[\d+\]\.id$/)).toHaveLength(3)
    expect(within(dialog).queryByText('Showing the first 50 problems.')).toBeNull()
  })

  it('drops malformed problem entries instead of rendering them', async () => {
    renderImport([
      invalidFile([
        { path: 'tz_requirements[0].text', message: 'Text is empty.' },
        { path: 7, message: 'not a string path' },
        'just a string',
        null,
        { path: 'tz_requirements[1].section' },
      ]),
    ])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getByText('tz_requirements[0].text')).toBeInTheDocument()
    expect(within(box).queryByText('not a string path')).toBeNull()
    expect(within(box).queryByText('just a string')).toBeNull()
    expect(within(box).queryByText('tz_requirements[1].section')).toBeNull()
  })

  it('Choose another file leaves the problems for the picker', async () => {
    renderImport([invalidFile(problems(3))])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    await within(dialog).findByRole('region', { name: 'Problems in the file' })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Choose another file' }))
    expect(await within(dialog).findByText('Choose a roadmap file')).toBeInTheDocument()
    expect(within(dialog).queryByRole('region', { name: 'Problems in the file' })).toBeNull()
  })

  it('shows the 2 MB line when the server answers 413', async () => {
    renderImport([
      { status: 413, body: { detail: 'The ТЗ file is over the 2 MB file cap.', code: 'payload_too_large' } },
    ])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    expect(
      await within(dialog).findByText('This file is larger than 2 MB. Pick the roadmap .json file.'),
    ).toBeInTheDocument()
    expect(posts).toHaveLength(1)
  })

  it('says the check failed when the preview fails for another reason', async () => {
    renderImport([{ status: 500, body: { detail: 'boom', code: 'internal_error' } }])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    expect(await within(dialog).findByText("Couldn't check the file.")).toBeInTheDocument()
    expect(within(dialog).getByText('Check your connection and try again.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
  })
})

describe('ImportTz: a failed apply', () => {
  it('keeps the preview, says nothing was changed, invalidates nothing and lets the lead retry', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 500, body: { detail: 'boom', code: 'internal_error' } },
      { status: 200, body: APPLIED },
    ])
    await waitFor(() => expect(overviewGets).toBe(1))
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText("Couldn't apply the import.")).toBeInTheDocument()
    expect(
      within(dialog).getByText('Nothing was changed. Check your connection and try again.'),
    ).toBeInTheDocument()
    expect(line('Items: 191 to create')).not.toBeNull()
    // A failed apply wrote nothing, so the page is not refetched.
    await flush()
    expect(overviewGets).toBe(1)
    // The loading icon's leave motion never ends in jsdom, so it stays in the button's name.
    const again = within(dialog).getByRole('button', { name: /Apply import/ })
    expect(again).not.toHaveClass('ant-btn-loading')
    expect(again).toBeEnabled()
    fireEvent.click(again)
    expect(await within(dialog).findByText('ТЗ imported')).toBeInTheDocument()
    expect(posts.map((p) => p.apply)).toEqual([false, true, true])
  })

  it.each([
    [403, 'forbidden', 'Nothing was changed. Only a lead can do that.'],
    [
      413,
      'payload_too_large',
      'Nothing was changed. This file is larger than 2 MB. Pick the roadmap .json file.',
    ],
  ])('says why when the apply is refused with %s %s', async (status, code, text) => {
    renderImport([{ status: 200, body: report() }, { status, body: { detail: 'x', code } }])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText("Couldn't apply the import.")).toBeInTheDocument()
    expect(within(dialog).getByText(text)).toBeInTheDocument()
    expect(within(dialog).queryByText(/Check your connection/)).toBeNull()
    expect(within(dialog).getByRole('button', { name: /Apply import/ })).toBeEnabled()
  })

  it('lists the problems when the apply finds the file invalid', async () => {
    renderImport([{ status: 200, body: report() }, invalidFile(problems(2))])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText("This file doesn't match the ТЗ format.")).toBeInTheDocument()
    expect(within(dialog).getByRole('region', { name: 'Problems in the file' })).toBeInTheDocument()
    expect(within(dialog).queryByText("Couldn't apply the import.")).toBeNull()
  })
})

describe('ImportTz: untrusted text (T-05.3-31)', () => {
  it('renders a warning with markup as literal text', async () => {
    const evil = '<script>alert(1)</script>'
    renderImport([{ status: 200, body: report({ warnings: [evil] }) }])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(within(dialog).getByText(evil)).toBeInTheDocument()
    expect(document.querySelector('script')).toBeNull()
  })

  it('renders an error message and path with markup as literal text', async () => {
    const img = '<img src=x onerror=alert(1)>'
    const script = '<script>alert(1)</script>'
    renderImport([invalidFile([{ path: script, message: img }])])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getByText(img)).toBeInTheDocument()
    expect(within(box).getByText(script)).toBeInTheDocument()
    expect(dialog.querySelector('img')).toBeNull()
    expect(document.querySelector('script')).toBeNull()
  })

  it('renders a differing code, a skipped link and a filename with markup as literal text', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    renderImport([
      {
        status: 200,
        body: report({
          items: { create: 190, unchanged: 0, differs: 1 },
          item_rows: [{ code: evil, action: 'differs', fields: [evil] }],
          links: { add: 282, already: 0, skipped_removed: 1 },
          link_skips: [{ ticket_key: evil, code: 'TZ-CHAT-03' }],
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog, `${evil}.json`)
    expect(within(dialog).getByText(`${evil}.json`)).toBeInTheDocument()
    fireEvent.click(within(dialog).getByText('Items that differ (1)'))
    expect(await within(dialog).findByText(evil)).toBeInTheDocument()
    expect(within(dialog).getByText(`Differs in: ${evil}`)).toBeInTheDocument()
    fireEvent.click(within(dialog).getByText('Links skipped (1)'))
    expect(await within(dialog).findByText(`${evil} · TZ-CHAT-03`)).toBeInTheDocument()
    expect(dialog.querySelector('img')).toBeNull()
  })
})
