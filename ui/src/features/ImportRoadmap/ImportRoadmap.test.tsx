import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ImportReport } from '@/entities/Phase'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ImportRoadmapButton } from './index'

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
 * Lets every pending request, state update and confirm render land before a "nothing" check.
 * Five `act` passes settle React and the RTK Query → fetch mock promise chain (microtasks only);
 * the last pass waits one timer turn too, for work AntD or rc-motion schedules with `setTimeout`.
 */
const flush = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => {})
  await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)))
}

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const counts = (create = 0, unchanged = 0, differs = 0) => ({ create, unchanged, differs })

// The real file's first preview (05.2-04): 15 phases, 13 backlog items, 23 dependencies and 118
// tickets, 44 of them TODO.
const report = (over: Partial<ImportReport> = {}): ImportReport => ({
  applied: false,
  phases: counts(15),
  backlog: counts(13),
  links_add: 23,
  tickets: { create: 118, create_todo: 44, create_backlog: 74, exists: 0, deleted_skipped: 0 },
  phase_rows: [],
  ticket_rows: [],
  warnings: [],
  created_keys: null,
  ...over,
})

const APPLIED = report({ applied: true, created_keys: { first: 'UL-1', last: 'UL-118' } })

const NOTHING_NEW = report({
  phases: counts(0, 15),
  backlog: counts(0, 13),
  links_add: 0,
  tickets: { create: 0, create_todo: 0, create_backlog: 0, exists: 118, deleted_skipped: 0 },
})

// The re-import report after the lead's edits (05.2 api-engine WR-01): a renumbered phase, a
// deleted one and a number given to another phase; their edges and tickets are left out.
const REIMPORT = report({
  phases: { create: 1, unchanged: 11, differs: 1, deleted_skipped: 1, num_taken: 1 },
  backlog: counts(0, 13),
  links_add: 1,
  link_rows: [{ phase: '16', depends_on: '15' }],
  links_skipped: [
    { phase: '6', depends_on: '3', reason: 'existing_phase' },
    { phase: '9', depends_on: '7', reason: 'skipped_phase' },
    { phase: '1', depends_on: '16', reason: 'would_loop', path: ['1', '16', '1'] },
  ],
  tickets: {
    create: 3,
    create_todo: 0,
    create_backlog: 3,
    exists: 110,
    deleted_skipped: 0,
    phase_skipped: 2,
  },
  phase_rows: [
    {
      num: '3',
      title: 'Профиль — аватар',
      is_backlog: false,
      action: 'differs',
      fields: ['num'],
      tracker_num: '3.1',
    },
    { num: '7', title: 'Файлы — загрузка', is_backlog: false, action: 'deleted_skipped', fields: [] },
    { num: '8', title: 'Поиск — индекс', is_backlog: false, action: 'num_taken', fields: [] },
    { num: '16', title: 'Новое — что-то', is_backlog: false, action: 'create', fields: [] },
  ],
  ticket_rows: [
    { phase: '7', title: 'Загрузить файл', action: 'phase_skipped', status: null, key: null },
    { phase: '8', title: 'Найти сообщение', action: 'phase_skipped', status: null, key: null },
  ],
})

const DOCUMENT = { phases: [{ num: '1', title: 'Основа — вход' }], backlog: [] }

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
let pendingResolve: ((r: Response) => void) | null = null

beforeEach(() => {
  fetchMock.mockReset()
  posts.length = 0
  pendingResolve = null
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

// `replies` answer POST /roadmap/import in turn; the last one repeats.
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
    if (path === '/roadmap/import' && req.method === 'POST') {
      posts.push(await req.clone().json())
      const reply = queue.length > 1 ? queue.shift()! : queue[0]
      if (reply === 'pending') {
        return new Promise<Response>((resolve) => {
          pendingResolve = resolve
        })
      }
      return json(reply.status, reply.body)
    }
    return json(404, { detail: 'nope', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <ImportRoadmapButton />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const openModal = async () => {
  fireEvent.click(screen.getByRole('button', { name: /Import roadmap/ }))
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
  screen.queryByText((_, el) => el?.getAttribute('data-part') === 'summary-line' && el.textContent === text)

describe('ImportRoadmap: the file pick', () => {
  it('opens the Modal with the step-1 copy and the Dragger', async () => {
    renderImport()
    const dialog = await openModal()
    expect(within(dialog).getByText('Import roadmap')).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'Load phases, backlog items and tickets from a roadmap file, like slack-analog-roadmap.json. Nothing changes until you apply. Phases and tickets that already exist are never overwritten.',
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
    expect(await within(dialog).findByText('Checking slack-analog-roadmap.json…')).toBeInTheDocument()
    expect(dialog.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
    await waitFor(() => expect(posts).toEqual([{ document: DOCUMENT, apply: false }]))
    // Nothing from the file reaches the upload list: it is read in the browser only.
    expect(dialog.querySelector('.ant-upload-list-item')).toBeNull()
  })
})

describe('ImportRoadmap: the preview', () => {
  it('shows the counts that are above zero, the rule line and the filename', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(within(dialog).getByText('slack-analog-roadmap.json')).toBeInTheDocument()
    expect(line('Phases: 15 to create')).not.toBeNull()
    expect(line('Backlog items: 13 to create')).not.toBeNull()
    expect(line('Dependencies: 23 to add')).not.toBeNull()
    expect(line('Tickets: 118 to create (44 as TODO, 74 as BACKLOG)')).not.toBeNull()
    expect(within(dialog).queryByText(/unchanged|already imported|deleted in the tracker/)).toBeNull()
    expect(
      within(dialog).getByText(
        'Existing phases keep their fields, and existing tickets stay as they are. New tickets in phases 1–5 start as TODO, the rest as BACKLOG. Nobody is assigned, and no ticket joins a cycle. A dependency is added only when this import creates at least one of its phases.',
      ),
    ).toBeInTheDocument()
    // The numbers are bold.
    expect(within(dialog).getByText('118').closest('strong')).not.toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeEnabled()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
    expect(within(dialog).queryByRole('alert')).toBeNull()
  })

  it('shows every part of a mixed second run', async () => {
    renderImport([
      {
        status: 200,
        body: report({
          phases: counts(1, 13, 1),
          backlog: counts(0, 13),
          links_add: 0,
          tickets: { create: 2, create_todo: 2, create_backlog: 0, exists: 115, deleted_skipped: 1 },
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(line('Phases: 1 to create · 13 unchanged · 1 differs (kept as it is)')).not.toBeNull()
    expect(line('Backlog items: 13 unchanged')).not.toBeNull()
    expect(line('Dependencies: nothing new')).not.toBeNull()
    expect(
      line('Tickets: 2 to create (2 as TODO) · 115 already imported · 1 deleted in the tracker, skipped'),
    ).not.toBeNull()
  })

  it('lists the first 20 warnings and counts the rest', async () => {
    const warnings = Array.from({ length: 25 }, (_, i) => `Warning number ${i + 1}`)
    renderImport([{ status: 200, body: report({ warnings }) }])
    const dialog = await openModal()
    await pickValid(dialog)
    const alert = dialog.querySelector('.ant-alert-warning') as HTMLElement
    expect(alert).not.toBeNull()
    expect(within(alert).getByText('25 warnings')).toBeInTheDocument()
    expect(within(alert).getByText('Warning number 20')).toBeInTheDocument()
    expect(within(alert).queryByText('Warning number 21')).toBeNull()
    expect(within(alert).getByText('…and 5 more.')).toBeInTheDocument()
    expect(within(alert).getByText("Warnings don't stop the import.")).toBeInTheDocument()
  })

  it('shows no warning Alert when there are none', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(dialog.querySelector('.ant-alert-warning')).toBeNull()
  })

  it('details the phases that differ and the tickets deleted in the tracker', async () => {
    renderImport([
      {
        status: 200,
        body: report({
          phases: counts(14, 0, 1),
          tickets: { create: 117, create_todo: 43, create_backlog: 74, exists: 0, deleted_skipped: 1 },
          phase_rows: [
            { num: '1', title: 'Основа — вход', is_backlog: false, action: 'unchanged', fields: [] },
            {
              num: '4',
              title: 'Профиль — аватар, статус',
              is_backlog: false,
              action: 'differs',
              fields: ['goal', 'success_criteria'],
            },
          ],
          ticket_rows: [
            { phase: '2', title: 'Сделать вход', action: 'exists', status: null, key: 'UL-3' },
            {
              phase: '5',
              title: 'Отправка сообщений',
              action: 'deleted_skipped',
              status: null,
              key: null,
            },
          ],
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByText('Phases that differ (1)'))
    expect(await within(dialog).findByText('4 · Профиль — аватар, статус')).toBeInTheDocument()
    expect(within(dialog).getByText('Differs in: goal, success criteria')).toBeInTheDocument()
    expect(within(dialog).queryByText('1 · Основа — вход')).toBeNull()
    fireEvent.click(within(dialog).getByText('Tickets deleted in the tracker (1)'))
    expect(await within(dialog).findByText('5 · Отправка сообщений')).toBeInTheDocument()
    expect(within(dialog).queryByText('2 · Сделать вход')).toBeNull()
  })

  it('counts the skipped phases, tickets and dependencies of a re-import', async () => {
    renderImport([{ status: 200, body: REIMPORT }])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      line(
        'Phases: 1 to create · 11 unchanged · 1 differs (kept as it is) · 1 deleted in the tracker, skipped · 1 number taken, skipped',
      ),
    ).not.toBeNull()
    expect(line('Dependencies: 1 to add · 3 not added')).not.toBeNull()
    expect(
      line('Tickets: 3 to create (3 as BACKLOG) · 110 already imported · 2 in a skipped phase, skipped'),
    ).not.toBeNull()
  })

  it('details the renumbered phase, the skipped phases and the edges it adds or leaves out', async () => {
    renderImport([{ status: 200, body: REIMPORT }])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByText('Phases that differ (1)'))
    expect(await within(dialog).findByText('3 (now 3.1) · Профиль — аватар')).toBeInTheDocument()
    expect(within(dialog).getByText('Differs in: number')).toBeInTheDocument()

    fireEvent.click(within(dialog).getByText('Phases skipped (2)'))
    expect(await within(dialog).findByText('7 · Файлы — загрузка')).toBeInTheDocument()
    expect(
      within(dialog).getByText("Deleted in the tracker, so it isn't created again."),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('8 · Поиск — индекс')).toBeInTheDocument()
    expect(within(dialog).getByText('Another imported phase has this number now.')).toBeInTheDocument()
    expect(within(dialog).queryByText('16 · Новое — что-то')).toBeNull()

    fireEvent.click(within(dialog).getByText('Dependencies to add (1)'))
    expect(await within(dialog).findByText('16 depends on 15')).toBeInTheDocument()

    fireEvent.click(within(dialog).getByText('Dependencies not added (3)'))
    expect(await within(dialog).findByText('6 depends on 3')).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'Both phases are already in the tracker, so their dependencies stay as they are.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('9 depends on 7')).toBeInTheDocument()
    expect(within(dialog).getByText('One of them is skipped by this import.')).toBeInTheDocument()
    // would_loop names the loop in the tracker's numbers, as plain text.
    expect(within(dialog).getByText('1 depends on 16')).toBeInTheDocument()
    expect(
      within(dialog).getByText("It would close a loop through the tracker's dependencies."),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('1 → 16 → 1')).toBeInTheDocument()

    fireEvent.click(within(dialog).getByText('Tickets in skipped phases (2)'))
    expect(await within(dialog).findByText('7 · Загрузить файл')).toBeInTheDocument()
    expect(within(dialog).getByText('8 · Найти сообщение')).toBeInTheDocument()
  })

  it('reads a report without the new fields as nothing skipped', async () => {
    // An older server omits the defaulted fields (all optional in the generated types).
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(line('Dependencies: 23 to add')).not.toBeNull()
    expect(within(dialog).queryByText(/skipped|not added/)).toBeNull()
  })

  it('shows no details panels when nothing differs or was deleted', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    expect(within(dialog).queryByText(/Phases that differ/)).toBeNull()
    expect(within(dialog).queryByText(/Tickets deleted in the tracker/)).toBeNull()
  })

  it('says nothing new also covers what it skips when the file has skipped items', async () => {
    renderImport([
      {
        status: 200,
        body: {
          ...NOTHING_NEW,
          phases: { create: 0, unchanged: 14, differs: 0, deleted_skipped: 1, num_taken: 0 },
        },
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      within(dialog).getByText(
        'Applying this file would change nothing: everything in it is already in the tracker or skipped.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).queryByText(/^Everything in this file/)).toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeDisabled()
  })

  it('says when nothing is new and disables Apply import', async () => {
    renderImport([{ status: 200, body: NOTHING_NEW }])
    const dialog = await openModal()
    await pickValid(dialog)
    expect(
      within(dialog).getByText(
        'Everything in this file is already in the tracker. Applying would change nothing.',
      ),
    ).toBeInTheDocument()
    expect(dialog.querySelector('.ant-alert-info')).not.toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Apply import' })).toBeDisabled()
    expect(line('Phases: 15 unchanged')).not.toBeNull()
    expect(line('Tickets: 118 already imported')).not.toBeNull()
  })
})

describe('ImportRoadmap: apply and the result', () => {
  it('applies the same document and shows the created counts and the key range', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 200, body: APPLIED },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('Roadmap imported')).toBeInTheDocument()
    expect(posts).toEqual([
      { document: DOCUMENT, apply: false },
      { document: DOCUMENT, apply: true },
    ])
    expect(
      within(dialog).getByText(
        'Created 15 phases, 13 backlog items, 23 dependencies and 118 tickets.',
      ),
    ).toBeInTheDocument()
    const first = within(dialog).getByRole('link', { name: 'UL-1' })
    const last = within(dialog).getByRole('link', { name: 'UL-118' })
    expect(first).toHaveAttribute('href', '/tickets/UL-1')
    expect(last).toHaveAttribute('href', '/tickets/UL-118')
    expect(first.closest('div')?.textContent).toBe('Tickets UL-1 to UL-118.')
    expect(within(dialog).queryByText(/Skipped/)).toBeNull()
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Back to roadmap' }))
    await waitFor(() => expect(modalClosed()).toBe(true))
  })

  it('uses singular words and names the skipped tickets', async () => {
    renderImport([
      { status: 200, body: report() },
      {
        status: 200,
        body: report({
          applied: true,
          phases: counts(1),
          backlog: counts(1),
          links_add: 1,
          tickets: { create: 1, create_todo: 1, create_backlog: 0, exists: 0, deleted_skipped: 2 },
          created_keys: { first: 'UL-7', last: 'UL-7' },
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(
      await within(dialog).findByText(
        'Created 1 phase, 1 backlog item, 1 dependency and 1 ticket.',
      ),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Skipped 2 tickets deleted in the tracker.')).toBeInTheDocument()
  })

  it('names what a re-import skipped and left out', async () => {
    renderImport([
      { status: 200, body: REIMPORT },
      {
        status: 200,
        body: {
          ...REIMPORT,
          // A skipped backlog item is named as one, not counted as a phase.
          backlog: { create: 0, unchanged: 12, differs: 0, deleted_skipped: 1, num_taken: 0 },
          applied: true,
          created_keys: { first: 'UL-120', last: 'UL-122' },
        },
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('Roadmap imported')).toBeInTheDocument()
    expect(
      within(dialog).getByText('Created 1 phase, 0 backlog items, 1 dependency and 3 tickets.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Skipped 1 phase and 1 backlog item deleted in the tracker.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Skipped 1 phase whose number another imported phase has now.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Skipped 2 tickets in skipped phases.')).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'Left out 3 dependencies between phases already in the tracker, on skipped phases, or that would close a loop.',
      ),
    ).toBeInTheDocument()
  })

  it('says No new tickets when the apply created none', async () => {
    renderImport([
      { status: 200, body: report() },
      {
        status: 200,
        body: report({
          applied: true,
          phases: counts(1),
          backlog: counts(0),
          links_add: 0,
          tickets: { create: 0, create_todo: 0, create_backlog: 0, exists: 0, deleted_skipped: 0 },
          created_keys: null,
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText('No new tickets.')).toBeInTheDocument()
    expect(within(dialog).queryByRole('link')).toBeNull()
  })

  it('closes the Modal when a created ticket key is followed', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 200, body: APPLIED },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    fireEvent.click(await within(dialog).findByRole('link', { name: 'UL-118' }))
    await waitFor(() => expect(modalClosed()).toBe(true))
  })

  it('locks the Modal while applying', async () => {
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
    expect(await within(dialog).findByText('Roadmap imported')).toBeInTheDocument()
  })
})

describe('ImportRoadmap: starting over', () => {
  it('Choose another file returns to the picker with the preview cleared', async () => {
    renderImport()
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Choose another file' }))
    expect(await within(dialog).findByText('Choose a roadmap file')).toBeInTheDocument()
    expect(within(dialog).queryByText('Preview')).toBeNull()
    expect(line('Phases: 15 to create')).toBeNull()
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

  it('ignores a preview that answers after the lead chose another file', async () => {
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

const problems = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    path: `phases[${i}].area`,
    message: `Input should be one of the areas (${i})`,
  }))

const invalidFile = (errors: unknown) => ({
  status: 422,
  body: { detail: 'The roadmap file has problems.', code: 'invalid_roadmap_file', errors },
})

describe('ImportRoadmap: bad files (D-16, UI-SPEC errors)', () => {
  it('refuses a file over 2 MB before reading it, with no request', async () => {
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
    // The picker stays, so the lead can choose another file at once.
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
    ['a JSON string', '"roadmap"'],
    ['JSON null', 'null'],
  ])('refuses %s with no request', async (_name, content) => {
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

  it('lists the problems of a file that does not match the format, first 50', async () => {
    renderImport([invalidFile(problems(50))])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    expect(
      await within(dialog).findByText("This file doesn't match the roadmap format."),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Fix these problems in the file and choose it again.'),
    ).toBeInTheDocument()
    const box = within(dialog).getByRole('region', { name: 'Problems in the file' })
    expect(box).toHaveAttribute('tabindex', '0')
    expect(box.style.maxHeight).toBe('240px')
    expect(box.style.overflow).toBe('auto')
    const path = within(box).getByText('phases[3].area')
    expect(path.closest('code')).not.toBeNull()
    expect(within(box).getByText('Input should be one of the areas (3)')).toBeInTheDocument()
    expect(within(box).getAllByText(/^phases\[\d+\]\.area$/)).toHaveLength(50)
    expect(within(dialog).getByText('Showing the first 50 problems.')).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Choose another file' })).toBeEnabled()
    expect(within(dialog).getByRole('button', { name: 'Cancel import' })).toBeEnabled()
    expect(within(dialog).queryByRole('button', { name: 'Apply import' })).toBeNull()
  })

  it('shows no first-50 line for a few problems', async () => {
    renderImport([invalidFile(problems(3))])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getAllByText(/^phases\[\d+\]\.area$/)).toHaveLength(3)
    expect(within(dialog).queryByText('Showing the first 50 problems.')).toBeNull()
  })

  it('counts the first-50 line on what the server sent, before dropping malformed entries', async () => {
    renderImport([invalidFile([...problems(49), { path: 7, message: 'not a string path' }])])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getAllByText(/^phases\[\d+\]\.area$/)).toHaveLength(49)
    expect(within(dialog).getByText('Showing the first 50 problems.')).toBeInTheDocument()
  })

  it('drops malformed problem entries instead of rendering them', async () => {
    renderImport([
      invalidFile([
        { path: 'phases[0].num', message: 'Use digits and dots.' },
        { path: 7, message: 'not a string path' },
        'just a string',
        null,
        { path: 'phases[1].title' },
      ]),
    ])
    const dialog = await openModal()
    pick(dialog, fileOf('slack-analog-roadmap.json', JSON.stringify(DOCUMENT)))
    const box = await within(dialog).findByRole('region', { name: 'Problems in the file' })
    expect(within(box).getByText('phases[0].num')).toBeInTheDocument()
    expect(within(box).queryByText('not a string path')).toBeNull()
    expect(within(box).queryByText('just a string')).toBeNull()
    expect(within(box).queryByText('phases[1].title')).toBeNull()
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
      { status: 413, body: { detail: 'The roadmap file is over 2 MB.', code: 'payload_too_large' } },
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

describe('ImportRoadmap: a failed apply', () => {
  it('keeps the preview, says nothing was changed and lets the lead apply again', async () => {
    renderImport([
      { status: 200, body: report() },
      { status: 500, body: { detail: 'boom', code: 'internal_error' } },
      { status: 200, body: APPLIED },
    ])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText("Couldn't apply the import.")).toBeInTheDocument()
    expect(
      within(dialog).getByText('Nothing was changed. Check your connection and try again.'),
    ).toBeInTheDocument()
    expect(line('Tickets: 118 to create (44 as TODO, 74 as BACKLOG)')).not.toBeNull()
    // The loading icon's leave motion never ends in jsdom, so it stays in the button's name.
    const again = within(dialog).getByRole('button', { name: /Apply import/ })
    expect(again).not.toHaveClass('ant-btn-loading')
    expect(again).toBeEnabled()
    fireEvent.click(again)
    expect(await within(dialog).findByText('Roadmap imported')).toBeInTheDocument()
    expect(posts.map((p) => p.apply)).toEqual([false, true, true])
  })

  it.each([
    [403, 'forbidden', 'Nothing was changed. Only a lead can do that.'],
    [413, 'payload_too_large', 'Nothing was changed. This file is larger than 2 MB. Pick the roadmap .json file.'],
  ])('says why when the apply is refused with %s %s', async (status, code, line) => {
    renderImport([{ status: 200, body: report() }, { status, body: { detail: 'x', code } }])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(await within(dialog).findByText("Couldn't apply the import.")).toBeInTheDocument()
    expect(within(dialog).getByText(line)).toBeInTheDocument()
    expect(within(dialog).queryByText(/Check your connection/)).toBeNull()
  })

  it('lists the problems when the apply finds the file invalid', async () => {
    renderImport([{ status: 200, body: report() }, invalidFile(problems(2))])
    const dialog = await openModal()
    await pickValid(dialog)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Apply import' }))
    expect(
      await within(dialog).findByText("This file doesn't match the roadmap format."),
    ).toBeInTheDocument()
    expect(within(dialog).getByRole('region', { name: 'Problems in the file' })).toBeInTheDocument()
    expect(within(dialog).queryByText("Couldn't apply the import.")).toBeNull()
  })
})

describe('ImportRoadmap: untrusted text (T-05.2-30)', () => {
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

  it('renders a phase title and a filename with markup as literal text', async () => {
    const evil = '<img src=x onerror=alert(1)>'
    renderImport([
      {
        status: 200,
        body: report({
          phases: counts(14, 0, 1),
          phase_rows: [
            { num: '4', title: evil, is_backlog: false, action: 'differs', fields: ['title'] },
          ],
        }),
      },
    ])
    const dialog = await openModal()
    await pickValid(dialog, `${evil}.json`)
    expect(within(dialog).getByText(`${evil}.json`)).toBeInTheDocument()
    fireEvent.click(within(dialog).getByText('Phases that differ (1)'))
    expect(await within(dialog).findByText(`4 · ${evil}`)).toBeInTheDocument()
    expect(dialog.querySelector('img')).toBeNull()
  })
})
