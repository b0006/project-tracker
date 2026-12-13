import { useState } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, Button, Form } from 'antd'
import { Provider } from 'react-redux'
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigationType,
  useParams,
} from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { useGetPhaseQuery, type PhaseDetail, type PhaseRow } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CriteriaListEditor } from './CriteriaListEditor'
import { PhaseEditor } from './index'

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

// The AntD Drawer and Modal tests here take 1-3 s each on their own, close to vitest's 5 s
// default once the whole suite runs in parallel on a small runner (05.2 ui R2 WR-04). This
// file only; it resets for the next file.
vi.setConfig({ testTimeout: 15_000 })

// AntD's Select and Drawer measure themselves; jsdom has no ResizeObserver.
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

const row = (num: string, over: Partial<PhaseRow> = {}): PhaseRow => {
  const backlog = num.startsWith('999.')
  return {
    id: Number(num.replace('.', '')),
    num,
    title: backlog ? `Backlog item ${num}` : `Theme ${num} — scope ${num}`,
    theme: backlog ? null : `Theme ${num}`,
    scope: backlog ? [] : [`scope ${num}`],
    is_backlog: backlog,
    area: 'FULLSTACK',
    status: 'TODO',
    optional: false,
    schedule: null,
    start_date: null,
    due_date: null,
    track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
    spec_labels: [],
    notes_md: null,
    depends_on: [],
    blocks: [],
    ready: true,
    progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
    closed_at: null,
    revision: 1,
    ...over,
  }
}

const detail = (over: Partial<PhaseDetail> = {}): PhaseDetail => ({
  id: 5,
  num: '5',
  title: 'Каналы и сообщения — каналы и ЛС',
  theme: 'Каналы и сообщения',
  scope: ['каналы и ЛС'],
  is_backlog: false,
  area: 'FULLSTACK',
  status: 'TODO',
  optional: false,
  schedule: null,
  start_date: null,
  due_date: null,
  track: { state: 'no_dates', expected_pct: null, expected_done: null, days_left: null },
  spec_labels: [],
  notes_md: null,
  goal: 'Members chat.',
  success_criteria: [],
  depends_on: [],
  blocks: [],
  ready: true,
  progress: { done: 0, total: 0, open_tickets: 0, by_status: {} },
  closed_at: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
  revision: 7,
  tickets: [],
  ...over,
})

const lead = {
  id: 1,
  username: 'lead',
  name: 'Lead',
  role: 'lead',
  is_active: true,
  must_change_password: false,
  avatar_color: null,
} as User

const ROWS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15'].map(
  (n) => row(n),
)
const BACKLOG = ['999.1', '999.2', '999.13'].map((n) => row(n))

type Write = { method: string; path: string; body: unknown }
type Reply = { status: number; body?: unknown } | 'pending'

const fetchMock = vi.fn()
let writes: Write[] = []
let gets: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  writes = []
  gets = []
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const Where = () => (
  <>
    <output aria-label="location">{useLocation().pathname}</output>
    <output aria-label="navigation">{useNavigationType()}</output>
  </>
)
const PhasePageStub = () => <p>Phase page {useParams().num}</p>

const CreateHarness = ({ seed }: { seed: PhaseRow[] }) => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button onClick={() => setOpen(true)}>Open editor</Button>
      <PhaseEditor mode="create" phases={seed} open={open} onClose={() => setOpen(false)} />
    </>
  )
}

interface Setup {
  list?: PhaseRow[]
  labels?: string[]
  /** Answers to POST/PATCH in turn (the last repeats). */
  write?: Reply | Reply[]
  /** GET /phases answers only once this settles. */
  listGate?: Promise<unknown>
  /** The first n GET /phases answers are 500s. */
  listFailures?: number
}

const makeStore = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(lead))
  return store
}

/** `phaseReplies` answer GET /phases/{num} per number, in turn (the last repeats). */
const mockApi = (
  { list = [...ROWS, ...BACKLOG], labels = [], write, listGate, listFailures = 0 }: Setup = {},
  phaseReplies: Record<string, PhaseDetail[]> = {},
) => {
  const writeQueue = Array.isArray(write) ? [...write] : write ? [write] : []
  let listFailing = listFailures
  const phaseQueues = Object.fromEntries(
    Object.entries(phaseReplies).map(([num, replies]) => [num, [...replies]]),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'GET') {
      gets.push(`${path}${url.search}`)
      if (path === '/phases') {
        await listGate
        if (listFailing > 0) {
          listFailing -= 1
          return json(500, { detail: 'boom', code: 'internal_error' })
        }
        return json(200, { phases: list })
      }
      if (path === '/labels') return json(200, labels)
      const queue = path.startsWith('/phases/')
        ? phaseQueues[decodeURIComponent(path.slice('/phases/'.length))]
        : undefined
      if (queue && queue.length > 0) {
        const reply = queue.length > 1 ? queue.shift()! : queue[0]
        return json(200, reply)
      }
      return json(404, { detail: 'nope', code: 'not_found' })
    }
    const text = await req.clone().text()
    writes.push({ method: req.method, path, body: text ? JSON.parse(text) : null })
    const reply = writeQueue.length > 1 ? writeQueue.shift()! : writeQueue[0]
    if (!reply) return json(500, { detail: 'boom', code: 'internal_error' })
    if (reply === 'pending') return new Promise<Response>(() => {})
    return json(reply.status, reply.body ?? {})
  })
}

const renderCreate = (setup: Setup = {}, seed: PhaseRow[] = [...ROWS, ...BACKLOG]) => {
  mockApi(setup)
  return render(
    <Provider store={makeStore()}>
      <MemoryRouter initialEntries={['/roadmap']}>
        <App>
          <Routes>
            <Route path="/roadmap" element={<CreateHarness seed={seed} />} />
            <Route path="/roadmap/:num" element={<PhasePageStub />} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const drawer = () => screen.findByRole('dialog')

/**
 * Lets every pending request, state update and confirm render land before a "nothing" check.
 * Five `act` passes settle React and the RTK Query → fetch mock promise chain (microtasks only);
 * the last pass waits one timer turn too, for work AntD or rc-motion schedules with `setTimeout`.
 */
const flush = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => {})
  await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)))
}

const pickOption = async (label: string, option: string) => {
  fireEvent.mouseDown(screen.getByLabelText(label))
  const found = await waitFor(() => {
    const el = Array.from(document.querySelectorAll('.ant-select-item-option')).find(
      (o) => o.getAttribute('title') === option || o.textContent === option,
    )
    expect(el).toBeDefined()
    return el as HTMLElement
  })
  fireEvent.click(found)
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })

const openCreate = async () => {
  fireEvent.click(screen.getByRole('button', { name: 'Open editor' }))
  return drawer()
}

describe('PhaseEditor: create (tracer)', () => {
  it('lead creates phase 16 and lands on its page', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '16', id: 16 }) } })
    const dialog = await openCreate()
    expect(within(dialog).getByText('New phase')).toBeInTheDocument()
    expect(screen.getByLabelText('Number')).toHaveValue('16')
    type('Theme', 'Файлы')
    type('Scope', 'загрузка, превью')
    await waitFor(() =>
      expect(screen.getByTestId('title-preview')).toHaveTextContent(
        'Title: Файлы — загрузка, превью',
      ),
    )
    await pickOption('Area', 'FULLSTACK')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Phase page 16')).toBeInTheDocument()
    expect(await screen.findByText('Created phase 16.')).toBeInTheDocument()
    expect(screen.getByLabelText('location')).toHaveTextContent('/roadmap/16')
    expect(writes).toEqual([
      {
        method: 'POST',
        path: '/phases',
        body: {
          num: '16',
          title: 'Файлы — загрузка, превью',
          area: 'FULLSTACK',
          status: 'TODO',
          goal: '',
          success_criteria: [],
          depends_on: [],
          spec_labels: [],
          schedule: null,
          start_date: null,
          due_date: null,
          optional: false,
          notes_md: null,
        },
      },
    ])
  })

  it('parks the phase in the backlog with the next free 999.x and a free Title', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '999.14', id: 99 }) } })
    const dialog = await openCreate()
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Park it in the backlog instead (999.14)' }),
    )
    expect(screen.getByLabelText('Number')).toHaveValue('999.14')
    expect(screen.queryByLabelText('Theme')).toBeNull()
    expect(within(dialog).getByText('Status: To do (backlog items stay To do).')).toBeInTheDocument()
    type('Title', 'PWA and an offline queue')
    await pickOption('Area', 'FRONTEND')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Phase page 999.14')).toBeInTheDocument()
    expect(writes[0].body).toMatchObject({
      num: '999.14',
      title: 'PWA and an offline queue',
      status: 'TODO',
      area: 'FRONTEND',
    })
  })

  it('sends nothing while a required field is empty', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '16' }) } })
    const dialog = await openCreate()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Give the phase a theme.')).toBeInTheDocument()
    expect(screen.getByText('List what the phase covers.')).toBeInTheDocument()
    expect(screen.getByText('Pick an area.')).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it('cannot be closed while the create is in flight', async () => {
    renderCreate({ write: 'pending' })
    const dialog = await openCreate()
    await fillRequired()
    // Found once, then cheap checks: see 'shows loading while saving and ignores a second click'.
    const button = within(dialog).getByRole('button', { name: 'Create phase' })
    fireEvent.click(button)
    await waitFor(() => expect(writes).toHaveLength(1))
    await waitFor(() => expect(button).toHaveClass('ant-btn-loading'))
    expect(within(dialog).queryByRole('button', { name: 'Close' })).toBeNull()
    expect(within(dialog).getByRole('button', { name: 'Discard draft' })).toBeDisabled()
    fireEvent.keyDown(dialog, { key: 'Escape', code: 'Escape', keyCode: 27 })
    fireEvent.click(document.querySelector('.ant-drawer-mask') as HTMLElement)
    await flush()
    expect(screen.queryByText('Discard your changes?')).toBeNull()
    expect(document.querySelector('.ant-drawer-open')).not.toBeNull()
    expect(writes).toHaveLength(1)
  })

  it('takes the default number from the full list when the seed misses phases', async () => {
    // Opened before GET /roadmap answered: the seed is empty, the full list has 1-15.
    renderCreate({}, [])
    const dialog = await openCreate()
    await waitFor(() => expect(screen.getByLabelText('Number')).toHaveValue('16'))
    // The recomputed default is not a change: closing asks nothing.
    fireEvent.click(within(dialog).getByRole('button', { name: 'Discard draft' }))
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
    expect(screen.queryByText('Discard your changes?')).toBeNull()
  })

  it('keeps a number the lead typed when the full list arrives', async () => {
    let release = () => {}
    const listGate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderCreate({ listGate }, [row('3')])
    const dialog = await openCreate()
    expect(screen.getByLabelText('Number')).toHaveValue('4')
    type('Number', '7')
    await waitFor(() => expect(gets).toContain('/phases?view=all'))
    release()
    // The Park button names the full list's next 999.x once it has landed.
    expect(
      await within(dialog).findByRole('button', { name: 'Park it in the backlog instead (999.14)' }),
    ).toBeInTheDocument()
    await flush()
    expect(screen.getByLabelText('Number')).toHaveValue('7')
    expect(within(dialog).getByText('New phase')).toBeInTheDocument()
  })

  it('recomputes a parked number from the full list until the lead edits it', async () => {
    // Parked before GET /phases?view=all answered: the seed has no backlog, so it offers 999.1,
    // which the full list (999.1-999.13) already has.
    let release = () => {}
    const listGate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderCreate({ listGate, write: { status: 201, body: detail({ num: '999.14', id: 99 }) } }, [
      row('3'),
    ])
    const dialog = await openCreate()
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Park it in the backlog instead (999.1)' }),
    )
    expect(screen.getByLabelText('Number')).toHaveValue('999.1')
    await waitFor(() => expect(gets).toContain('/phases?view=all'))
    release()
    await waitFor(() => expect(screen.getByLabelText('Number')).toHaveValue('999.14'))
    type('Title', 'PWA and an offline queue')
    await pickOption('Area', 'FRONTEND')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Phase page 999.14')).toBeInTheDocument()
    expect(writes[0].body).toMatchObject({ num: '999.14' })
  })

  it('recomputes a parked number when the lead typed in Number before Park', async () => {
    // The lead typed a number, then picked Park before GET /phases?view=all answered: Park is a
    // computed number, not a typed one, so the full list still moves it off the seed's 999.1.
    let release = () => {}
    const listGate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderCreate({ listGate, write: { status: 201, body: detail({ num: '999.14', id: 99 }) } }, [
      row('3'),
    ])
    const dialog = await openCreate()
    type('Number', '7')
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Park it in the backlog instead (999.1)' }),
    )
    expect(screen.getByLabelText('Number')).toHaveValue('999.1')
    await waitFor(() => expect(gets).toContain('/phases?view=all'))
    release()
    await waitFor(() => expect(screen.getByLabelText('Number')).toHaveValue('999.14'))
    type('Title', 'PWA and an offline queue')
    await pickOption('Area', 'FRONTEND')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Phase page 999.14')).toBeInTheDocument()
    expect(writes[0].body).toMatchObject({ num: '999.14' })
  })

  it('keeps a parked number the lead then typed themselves when the full list arrives', async () => {
    // A keystroke after Park freezes the number again, even when it spells the parked one.
    let release = () => {}
    const listGate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderCreate({ listGate }, [row('3')])
    const dialog = await openCreate()
    fireEvent.click(
      within(dialog).getByRole('button', { name: 'Park it in the backlog instead (999.1)' }),
    )
    type('Number', '999.2')
    type('Number', '999.1')
    await waitFor(() => expect(gets).toContain('/phases?view=all'))
    release()
    await flush()
    expect(screen.getByLabelText('Number')).toHaveValue('999.1')
  })

  it('defaults to 1 on an empty roadmap', async () => {
    renderCreate({ list: [] }, [])
    await openCreate()
    expect(screen.getByLabelText('Number')).toHaveValue('1')
  })
})

// Rows by their data attributes: label queries over the whole Drawer are slow in jsdom.
const rows = () =>
  Array.from(document.querySelectorAll<HTMLTextAreaElement>('textarea[data-part="text"]'))
const criterion = (i: number) => rows()[i - 1]
const criteriaValues = () => rows().map((t) => t.value)
const addButton = () => document.querySelector<HTMLButtonElement>('button[data-part="add"]')!
const rowButton = (label: string) =>
  document.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!

const addCriteria = async (...texts: string[]) => {
  for (const text of texts) {
    const before = rows().length
    fireEvent.click(addButton())
    await waitFor(() => expect(rows()).toHaveLength(before + 1))
    fireEvent.change(rows()[before], { target: { value: text } })
  }
}

const fillRequired = async () => {
  type('Theme', 'Файлы')
  type('Scope', 'загрузка')
  await pickOption('Area', 'FULLSTACK')
}

describe('PhaseEditor: rules and comfortable fields', () => {
  it('shows the shared rule copy on the fields and sends nothing', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '16' }) } })
    const dialog = await openCreate()
    type('Number', '05')
    type('Theme', 'A — B')
    type('Scope', 'x')
    type('Schedule (optional)', 's'.repeat(101))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(
      await screen.findByText(
        'Use digits separated by dots, like 5, 5.2 or 999.4, with no leading zeros.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Put the dash between the theme and the scope, not inside the theme.'),
    ).toBeInTheDocument()
    expect(screen.getByText('Keep the schedule under 100 characters.')).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it('keeps the goal under 4,000 characters', async () => {
    renderCreate()
    const dialog = await openCreate()
    await fillRequired()
    type('Goal', 'g'.repeat(4001))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Keep the goal under 4,000 characters.')).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it.each(['messaging', 'Messaging', 'SPEC:Messaging'])(
    'typing %s in Spec labels adds spec:messaging',
    async (typed) => {
      renderCreate({
        labels: ['spec:login', 'size:M'],
        write: { status: 201, body: detail({ num: '16' }) },
      })
      const dialog = await openCreate()
      await fillRequired()
      const input = screen.getByLabelText('Spec labels (optional)')
      fireEvent.mouseDown(input)
      fireEvent.change(input, { target: { value: typed } })
      fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', keyCode: 13 })
      fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
      await waitFor(() => expect(writes).toHaveLength(1))
      expect(writes[0].body).toMatchObject({ spec_labels: ['spec:messaging'] })
    },
  )

  it('offers only the existing spec:* labels', async () => {
    renderCreate({ labels: ['spec:login', 'size:M', 'bug'] })
    await openCreate()
    fireEvent.mouseDown(screen.getByLabelText('Spec labels (optional)'))
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) =>
          o.getAttribute('title'),
        ),
      ).toEqual(['spec:login']),
    )
  })

  it('refuses a spec label that breaks the rule', async () => {
    renderCreate()
    const dialog = await openCreate()
    await fillRequired()
    const input = screen.getByLabelText('Spec labels (optional)')
    fireEvent.mouseDown(input)
    fireEvent.change(input, { target: { value: 'spec:bad_label' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', keyCode: 13 })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(
      await screen.findByText(
        'Spec labels use lowercase letters, numbers and dashes after spec:, like spec:login.',
      ),
    ).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it('lists Depends on numbered first then backlog, in number order, with the status word', async () => {
    const list = [
      row('999.10'),
      row('5.10', { status: 'IN_PROGRESS' }),
      row('999.2'),
      row('5.9', { status: 'DONE' }),
      row('3'),
    ]
    renderCreate({ list }, list)
    await openCreate()
    fireEvent.mouseDown(screen.getByLabelText('Depends on (optional)'))
    await waitFor(() => {
      const options = Array.from(document.querySelectorAll('.ant-select-item-option'))
      expect(options.map((o) => o.getAttribute('title'))).toEqual([
        '3 · Theme 3',
        '5.9 · Theme 5.9',
        '5.10 · Theme 5.10',
        '999.2 · Backlog item 999.2',
        '999.10 · Backlog item 999.10',
      ])
      expect(options[1].textContent).toContain('Done')
      expect(options[2].textContent).toContain('In progress')
    })
  })

  it('sends the picked dependencies', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '16' }) } })
    const dialog = await openCreate()
    await fillRequired()
    const deps = screen.getByLabelText('Depends on (optional)')
    fireEvent.mouseDown(deps)
    fireEvent.change(deps, { target: { value: '15' } })
    await pickOption('Depends on (optional)', '15 · Theme 15')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0].body).toMatchObject({ depends_on: ['15'] })
  })

  it('previews the goal through the sanitised Markdown, and says when there is nothing', async () => {
    renderCreate()
    const dialog = await openCreate()
    const goalField = within(dialog).getByLabelText('Goal').closest('.ant-form-item') as HTMLElement
    fireEvent.click(within(goalField).getByText('Preview'))
    expect(await within(goalField).findByText('Nothing to preview yet.')).toBeInTheDocument()
    fireEvent.click(within(goalField).getByText('Write'))
    type('Goal', 'Members **chat**. <img src=x onerror=alert(1)>')
    fireEvent.click(within(goalField).getByText('Preview'))
    expect(await within(goalField).findByText('chat', { selector: 'strong' })).toBeInTheDocument()
    expect(goalField.querySelector('img')).toBeNull()
  })

  it('moves criteria with focus on the moved row and disables the ends', async () => {
    renderCreate()
    await openCreate()
    await addCriteria('a', 'b', 'c', 'd')
    expect(rowButton('Move criterion 1 up')).toBeDisabled()
    expect(rowButton('Move criterion 4 down')).toBeDisabled()
    expect(rowButton('Move criterion 2 down')).toBeEnabled()
    fireEvent.click(rowButton('Move criterion 2 down'))
    await waitFor(() => expect(criteriaValues()).toEqual(['a', 'c', 'b', 'd']))
    await waitFor(() => expect(document.activeElement).toBe(rowButton('Move criterion 3 down')))
    fireEvent.click(rowButton('Move criterion 3 up'))
    await waitFor(() => expect(criteriaValues()).toEqual(['a', 'b', 'c', 'd']))
    await waitFor(() => expect(document.activeElement).toBe(rowButton('Move criterion 2 up')))
    // At an end the moved row's same button is disabled: focus takes the other one.
    fireEvent.click(rowButton('Move criterion 2 up'))
    await waitFor(() => expect(criteriaValues()).toEqual(['b', 'a', 'c', 'd']))
    await waitFor(() => expect(document.activeElement).toBe(rowButton('Move criterion 1 down')))
  })

  it('after a remove focuses the next row, or Add criterion after the last', async () => {
    renderCreate()
    await openCreate()
    await addCriteria('a', 'b', 'c')
    fireEvent.click(rowButton('Remove criterion 2'))
    await waitFor(() => expect(criteriaValues()).toEqual(['a', 'c']))
    await waitFor(() => expect(document.activeElement).toBe(criterion(2)))
    fireEvent.click(rowButton('Remove criterion 2'))
    await waitFor(() => expect(criteriaValues()).toEqual(['a']))
    await waitFor(() => expect(document.activeElement).toBe(addButton()))
  })

  it('focuses a new row', async () => {
    renderCreate()
    await openCreate()
    fireEvent.click(addButton())
    await waitFor(() => expect(document.activeElement).toBe(criterion(1)))
    expect(criterion(1)).toHaveAccessibleName('Criterion 1')
  })

  it('refuses a criterion over 500 characters and drops blank rows from the body', async () => {
    renderCreate({ write: { status: 201, body: detail({ num: '16' }) } })
    const dialog = await openCreate()
    await fillRequired()
    await addCriteria('z'.repeat(501))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    expect(await screen.findByText('Keep each criterion under 500 characters.')).toBeInTheDocument()
    expect(writes).toEqual([])
    fireEvent.change(criterion(1), { target: { value: 'A member uploads a file' } })
    await addCriteria('   ')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0].body).toMatchObject({ success_criteria: ['A member uploads a file'] })
  })
})

describe('CriteriaListEditor', () => {
  const renderList = (criteria: string[]) =>
    render(
      <Form initialValues={{ success_criteria: criteria }}>
        <CriteriaListEditor />
      </Form>,
    )

  it('stops at 20 rows with the helper line', async () => {
    renderList(Array.from({ length: 19 }, (_, i) => `c${i}`))
    expect(addButton()).toBeEnabled()
    expect(screen.queryByText('A phase can have up to 20 success criteria.')).toBeNull()
    fireEvent.click(addButton())
    await waitFor(() => expect(rows()).toHaveLength(20))
    expect(addButton()).toBeDisabled()
    expect(screen.getByText('A phase can have up to 20 success criteria.')).toBeInTheDocument()
  })
})

/** The detail page's part: the phase from its query, and the editor opened on it. */
const EditHarness = () => {
  const { num = '' } = useParams()
  const { data } = useGetPhaseQuery({ num })
  const [open, setOpen] = useState(false)
  if (!data) return <p>Loading phase {num}</p>
  return (
    <>
      <p>Phase page {data.num}</p>
      <Button onClick={() => setOpen(true)}>Open editor</Button>
      <PhaseEditor mode="edit" phase={data} open={open} onClose={() => setOpen(false)} />
    </>
  )
}

const renderEdit = (
  loaded: PhaseDetail | PhaseDetail[],
  setup: Setup = {},
  more: Record<string, PhaseDetail[]> = {},
) => {
  const replies = Array.isArray(loaded) ? loaded : [loaded]
  mockApi(setup, { [replies[0].num]: replies, ...more })
  return render(
    <Provider store={makeStore()}>
      <MemoryRouter initialEntries={[`/roadmap/${replies[0].num}`]}>
        <App>
          <Routes>
            <Route path="/roadmap/:num" element={<EditHarness />} />
          </Routes>
          <Where />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const openEdit = async () => {
  fireEvent.click(await screen.findByRole('button', { name: 'Open editor' }))
  return drawer()
}

// While a save runs the button's name gains AntD's loading icon label.
const save = (dialog: HTMLElement) =>
  fireEvent.click(within(dialog).getByRole('button', { name: /Save phase/ }))

/**
 * An App.useApp() confirm by its title (AntD gives the confirm dialog no accessible name). The
 * newest one: under jsdom a closed confirm stays in the DOM.
 */
const confirmDialog = async (title: string) => {
  const found = await screen.findAllByText(title)
  return found[found.length - 1].closest('[role="dialog"]') as HTMLElement
}

const drawerClosed = () =>
  waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())

const phaseGets = (num: string) => gets.filter((g) => g === `/phases/${num}`)

describe('PhaseEditor: edit', () => {
  it('opens Edit phase 5 prefilled, with Save phase and Stop editing', async () => {
    renderEdit(detail({ spec_labels: ['spec:messaging'], success_criteria: ['A member sends'] }))
    const dialog = await openEdit()
    expect(within(dialog).getByText('Edit phase 5')).toBeInTheDocument()
    expect(screen.getByLabelText('Number')).toHaveValue('5')
    expect(screen.getByLabelText('Theme')).toHaveValue('Каналы и сообщения')
    expect(screen.getByLabelText('Scope')).toHaveValue('каналы и ЛС')
    expect(screen.getByLabelText('Goal')).toHaveValue('Members chat.')
    expect(criterion(1)).toHaveValue('A member sends')
    expect(within(dialog).getByRole('button', { name: 'Save phase' })).toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Stop editing' })).toBeInTheDocument()
    expect(within(dialog).queryByRole('button', { name: /Park it in the backlog/ })).toBeNull()
  })

  it('PATCHes only the changed goal with the revision', async () => {
    renderEdit(detail(), { write: { status: 200, body: detail({ goal: 'New goal', revision: 8 }) } })
    const dialog = await openEdit()
    type('Goal', 'New goal')
    save(dialog)
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { goal: 'New goal', revision: 7 } },
    ])
    await drawerClosed()
  })

  it('sets both dates in one PATCH and clears them as a pair', async () => {
    const dated = detail({ start_date: '2026-11-09', due_date: '2026-11-20', revision: 8 })
    renderEdit(detail(), { write: { status: 200, body: dated } })
    const dialog = await openEdit()
    expect(screen.getByLabelText('Start date (optional)')).toHaveValue('')
    type('Start date (optional)', '2026-11-09')
    type('Due date (optional)', '2026-11-20')
    save(dialog)
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes).toEqual([
      {
        method: 'PATCH',
        path: '/phases/5',
        body: { start_date: '2026-11-09', due_date: '2026-11-20', revision: 7 },
      },
    ])
    await drawerClosed()
  })

  it('loads the dates and clears both with nulls', async () => {
    const dated = detail({ start_date: '2026-11-09', due_date: '2026-11-20' })
    renderEdit(dated, { write: { status: 200, body: detail({ revision: 8 }) } })
    const dialog = await openEdit()
    expect(screen.getByLabelText('Start date (optional)')).toHaveValue('2026-11-09')
    expect(screen.getByLabelText('Due date (optional)')).toHaveValue('2026-11-20')
    type('Start date (optional)', '')
    type('Due date (optional)', '')
    save(dialog)
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { start_date: null, due_date: null, revision: 7 } },
    ])
    await drawerClosed()
  })

  it('refuses one date alone and a due date before the start, sending nothing', async () => {
    renderEdit(detail())
    const dialog = await openEdit()
    type('Start date (optional)', '2026-11-20')
    save(dialog)
    expect(await screen.findByText('Set both dates, or clear both.')).toBeInTheDocument()
    type('Due date (optional)', '2026-11-09')
    save(dialog)
    expect(
      await screen.findByText("The due date can't be before the start date."),
    ).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it('saving with no change sends nothing, says so and closes', async () => {
    renderEdit(detail({ depends_on: [{ num: '3', title: 'Theme 3 — scope 3', status: 'DONE' }] }))
    const dialog = await openEdit()
    save(dialog)
    expect(await screen.findByText('No changes to save.')).toBeInTheDocument()
    expect(writes).toEqual([])
    await drawerClosed()
  })

  it('renumbers 5 to 5.5, replaces the URL and names both numbers', async () => {
    renderEdit(
      detail(),
      { write: { status: 200, body: detail({ num: '5.5', revision: 8 }) } },
      { '5.5': [detail({ num: '5.5', revision: 8 })] },
    )
    const dialog = await openEdit()
    const renumberLine =
      "Renumbering keeps the phase's tickets and dependencies. Other phases show the new number."
    expect(within(dialog).queryByText(renumberLine)).toBeNull()
    type('Number', '5.5')
    expect(await within(dialog).findByText(renumberLine)).toBeInTheDocument()
    save(dialog)
    expect(await screen.findByText('Saved phase 5.5 (was 5).')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { num: '5.5', revision: 7 } },
    ])
    expect(screen.getByLabelText('location')).toHaveTextContent('/roadmap/5.5')
    expect(screen.getByLabelText('navigation')).toHaveTextContent('REPLACE')
  })

  it('999.4 to 16 prefills Theme with the old title and asks to split it', async () => {
    const item = detail({
      num: '999.4',
      is_backlog: true,
      theme: null,
      scope: [],
      title: 'Web Push и email',
    })
    renderEdit(item, { write: { status: 200, body: detail({ num: '16' }) } }, { '16': [detail({ num: '16' })] })
    const dialog = await openEdit()
    expect(screen.getByLabelText('Title')).toHaveValue('Web Push и email')
    type('Number', '16')
    await waitFor(() => expect(screen.getByLabelText('Theme')).toHaveValue('Web Push и email'))
    expect(screen.getByLabelText('Scope')).toHaveValue('')
    expect(
      within(dialog).getByText(
        'A numbered phase needs a theme and a scope. Split the title into the two fields.',
      ),
    ).toBeInTheDocument()
    save(dialog)
    expect(await screen.findByText('List what the phase covers.')).toBeInTheDocument()
    expect(writes).toEqual([])
    type('Scope', 'браузер, почта')
    save(dialog)
    expect(await screen.findByText('Saved phase 16 (was 999.4).')).toBeInTheDocument()
    expect(writes[0].body).toEqual({
      num: '16',
      title: 'Web Push и email — браузер, почта',
      revision: 7,
    })
  })

  it('5 to 999.20 prefills Title, sets To do and explains the backlog', async () => {
    renderEdit(
      detail({ status: 'IN_PROGRESS' }),
      { write: { status: 200, body: detail({ num: '999.20' }) } },
      { '999.20': [detail({ num: '999.20' })] },
    )
    const dialog = await openEdit()
    type('Number', '999.20')
    await waitFor(() =>
      expect(screen.getByLabelText('Title')).toHaveValue('Каналы и сообщения — каналы и ЛС'),
    )
    expect(
      within(dialog).getByText('Backlog items stay To do. Renumber it to schedule it again.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Status: To do (backlog items stay To do).')).toBeInTheDocument()
    save(dialog)
    expect(await screen.findByText('Saved phase 999.20 (was 5).')).toBeInTheDocument()
    expect(writes[0].body).toEqual({ num: '999.20', status: 'TODO', revision: 7 })
  })

  it('keeps the status when the number passes through 999.x and comes back', async () => {
    renderEdit(detail({ status: 'DONE', closed_at: '2026-11-05T10:00:00Z' }), {
      write: { status: 200, body: detail({ status: 'DONE', goal: 'New goal', revision: 8 }) },
    })
    const dialog = await openEdit()
    // "999" alone is already a backlog number while "9990" is being typed.
    type('Number', '999')
    expect(
      await within(dialog).findByText('Status: To do (backlog items stay To do).'),
    ).toBeInTheDocument()
    type('Number', '999.20')
    type('Number', '5')
    const status = (await within(dialog).findByLabelText('Status')).closest(
      '.ant-select',
    ) as HTMLElement
    expect(within(status).getByText('Done')).toBeInTheDocument()
    type('Goal', 'New goal')
    save(dialog)
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes).toEqual([
      { method: 'PATCH', path: '/phases/5', body: { goal: 'New goal', revision: 7 } },
    ])
  })

  it('puts phase_num_taken on Number and clears it when the number changes', async () => {
    renderEdit(detail(), {
      write: { status: 409, body: { detail: 'x', code: 'phase_num_taken' } },
    })
    const dialog = await openEdit()
    type('Number', '6')
    save(dialog)
    expect(await screen.findByText('Phase 6 already exists. Pick another number.')).toBeInTheDocument()
    type('Number', '6.1')
    await waitFor(() =>
      expect(screen.queryByText('Phase 6 already exists. Pick another number.')).toBeNull(),
    )
  })

  it('puts invalid_phase_title on Theme', async () => {
    renderEdit(detail(), {
      write: { status: 422, body: { detail: 'x', code: 'invalid_phase_title' } },
    })
    const dialog = await openEdit()
    type('Scope', 'каналы, ЛС')
    save(dialog)
    const theme = within(dialog).getByLabelText('Theme').closest('.ant-form-item') as HTMLElement
    expect(
      await within(theme).findByText(
        'Write the title as a theme, a dash and the scope, like Files — upload, previews, limits. Backlog items (999.x) can use any title.',
      ),
    ).toBeInTheDocument()
  })

  it('puts invalid_phase on the field the server names', async () => {
    renderEdit(detail(), {
      write: { status: 422, body: { detail: 'x', code: 'invalid_phase', field: 'schedule' } },
    })
    const dialog = await openEdit()
    type('Schedule (optional)', 'W3')
    save(dialog)
    const schedule = within(dialog)
      .getByLabelText('Schedule (optional)')
      .closest('.ant-form-item') as HTMLElement
    expect(
      await within(schedule).findByText('Keep the schedule under 100 characters.'),
    ).toBeInTheDocument()
  })

  it.each(['tz_refs', 'toString', 'constructor'])(
    'toasts the invalid_phase line when the field is %s, not one the form has',
    async (field) => {
      renderEdit(detail(), {
        write: { status: 422, body: { detail: 'x', code: 'invalid_phase', field } },
      })
      const dialog = await openEdit()
      type('Goal', 'New goal')
      save(dialog)
      expect(
        await screen.findByText(
          "One of the phase's fields is too long or not allowed. Check it and save again.",
        ),
      ).toBeInTheDocument()
    },
  )

  it('shows a phase_cycle path on Depends on as text', async () => {
    renderEdit(detail(), {
      write: { status: 422, body: { detail: 'x', code: 'phase_cycle', path: ['5', '6', '5'] } },
    })
    const dialog = await openEdit()
    await pickOption('Depends on (optional)', '6 · Theme 6')
    save(dialog)
    expect(
      await screen.findByText('That makes a loop: 5 → 6 → 5. Remove one of these dependencies.'),
    ).toBeInTheDocument()
  })

  it('names unknown_phases on Depends on', async () => {
    renderEdit(detail(), {
      write: { status: 422, body: { detail: 'x', code: 'unknown_phases', nums: ['7.1'] } },
    })
    const dialog = await openEdit()
    await pickOption('Depends on (optional)', '6 · Theme 6')
    save(dialog)
    expect(
      await screen.findByText(
        "These phases don't exist anymore: 7.1. Remove them and save again.",
      ),
    ).toBeInTheDocument()
  })

  it('keeps the form on stale_phase and Reload phase brings the new version', async () => {
    renderEdit(
      [detail(), detail({ goal: 'Their goal', revision: 9 })],
      {
        write: [
          { status: 409, body: { detail: 'x', code: 'stale_phase', revision: 9 } },
          { status: 200, body: detail({ goal: 'Mine again', revision: 10 }) },
        ],
      },
    )
    const dialog = await openEdit()
    type('Goal', 'My goal')
    save(dialog)
    expect(await within(dialog).findByText('Someone else changed this phase.')).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        'Reload to see their version. Your edits are still in the form; copy anything you want to keep first.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Goal')).toHaveValue('My goal')
    const before = phaseGets('5').length
    fireEvent.click(within(dialog).getByRole('button', { name: 'Reload phase' }))
    await waitFor(() => expect(screen.getByLabelText('Goal')).toHaveValue('Their goal'))
    expect(phaseGets('5').length).toBeGreaterThan(before)
    expect(within(dialog).queryByText('Someone else changed this phase.')).toBeNull()
    type('Goal', 'Mine again')
    save(dialog)
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes[1].body).toEqual({ goal: 'Mine again', revision: 9 })
  })

  it("toasts Couldn't save the phase on a server error", async () => {
    renderEdit(detail(), { write: { status: 500, body: { detail: 'x', code: 'internal_error' } } })
    const dialog = await openEdit()
    type('Goal', 'New goal')
    save(dialog)
    expect(await screen.findByText("Couldn't save the phase. Try again.")).toBeInTheDocument()
    expect(document.querySelector('.ant-drawer-open')).not.toBeNull()
  })

  it('asks before saving Done with open tickets; Keep phase open keeps the form', async () => {
    renderEdit(
      detail({ status: 'IN_PROGRESS', progress: { done: 1, total: 3, open_tickets: 2, by_status: {} } }),
      { write: { status: 200, body: detail({ status: 'DONE', revision: 8 }) } },
    )
    const dialog = await openEdit()
    await pickOption('Status', 'Done')
    save(dialog)
    const confirm = await confirmDialog('Mark phase 5 done with 2 open tickets?')
    fireEvent.click(within(confirm).getByRole('button', { name: 'Keep phase open' }))
    await flush()
    expect(writes).toEqual([])
    expect(document.querySelector('.ant-drawer-open')).not.toBeNull()
    save(dialog)
    const again = await confirmDialog('Mark phase 5 done with 2 open tickets?')
    fireEvent.click(within(again).getByRole('button', { name: 'Mark phase done' }))
    expect(await screen.findByText('Saved phase 5.')).toBeInTheDocument()
    expect(writes[0].body).toEqual({ status: 'DONE', revision: 7 })
  })

  it('asks before closing with changes on Stop editing, the close button and Esc', async () => {
    renderEdit(detail())
    const dialog = await openEdit()
    type('Goal', 'Typed')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Stop editing' }))
    // One confirm per close attempt (a closed one stays in the jsdom DOM).
    const count = async (n: number) =>
      waitFor(() =>
        expect(
          new Set(
            screen.getAllByText('Discard your changes?').map((el) => el.closest('[role="dialog"]')),
          ).size,
        ).toBe(n),
      )
    await count(1)
    let confirm = await confirmDialog('Discard your changes?')
    expect(within(confirm).getByText('What you typed in this phase is lost.')).toBeInTheDocument()
    fireEvent.click(within(confirm).getByRole('button', { name: 'Keep editing' }))
    await flush()
    expect(screen.getByLabelText('Goal')).toHaveValue('Typed')

    fireEvent.click(within(dialog).getByRole('button', { name: 'Close' }))
    await count(2)
    confirm = await confirmDialog('Discard your changes?')
    fireEvent.click(within(confirm).getByRole('button', { name: 'Keep editing' }))
    await flush()

    fireEvent.keyDown(dialog, { key: 'Escape', code: 'Escape', keyCode: 27 })
    await count(3)
    confirm = await confirmDialog('Discard your changes?')
    const discard = within(confirm).getByRole('button', { name: 'Discard changes' })
    expect(discard).toHaveClass('ant-btn-dangerous')
    fireEvent.click(discard)
    await drawerClosed()
    expect(writes).toEqual([])
  })

  it('closes at once without changes', async () => {
    renderEdit(detail())
    const dialog = await openEdit()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Stop editing' }))
    await drawerClosed()
    expect(screen.queryByText('Discard your changes?')).toBeNull()
  })

  it('shows loading while saving and ignores a second click', async () => {
    renderEdit(detail(), { write: 'pending' })
    const dialog = await openEdit()
    // Found once: a role query by name blocks ~250 ms on this Drawer in jsdom, and as the waitFor
    // check it used up the 1 s on a loaded machine before the loading render landed.
    const button = within(dialog).getByRole('button', { name: 'Save phase' })
    type('Goal', 'New goal')
    fireEvent.click(button)
    // The PATCH goes out first (its reply never comes); the button shows it one render later.
    await waitFor(() => expect(writes).toHaveLength(1))
    await waitFor(() => expect(button).toHaveClass('ant-btn-loading'))
    fireEvent.click(button)
    await flush()
    expect(writes).toHaveLength(1)
    expect(screen.getByLabelText('Goal')).not.toBeDisabled()
  })

  it('lists what the phase blocks, read only, and leaves itself out of Depends on', async () => {
    renderEdit(
      detail({
        blocks: [
          { num: '7', title: 'Theme 7 — scope 7', status: 'TODO' },
          { num: '6', title: 'Theme 6 — scope 6', status: 'TODO' },
        ],
      }),
    )
    const dialog = await openEdit()
    expect(within(dialog).getByText('Blocks: 6, 7. Change it on those phases.')).toBeInTheDocument()
    fireEvent.mouseDown(screen.getByLabelText('Depends on (optional)'))
    await waitFor(() =>
      expect(document.querySelectorAll('.ant-select-item-option').length).toBeGreaterThan(0),
    )
    const titles = Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) =>
      o.getAttribute('title'),
    )
    expect(titles).not.toContain('5 · Theme 5')
    expect(titles).toContain('4 · Theme 4')
  })

  it('shows Depends on as loading, with the labels from the phase, while the list loads', async () => {
    let release = () => {}
    const listGate = new Promise<void>((resolve) => {
      release = resolve
    })
    renderEdit(
      detail({ depends_on: [{ num: '3', title: 'Theme 3 — scope 3', status: 'DONE' }] }),
      { listGate },
    )
    const dialog = await openEdit()
    await waitFor(() => expect(gets).toContain('/phases?view=all'))
    const field = within(dialog)
      .getByLabelText('Depends on (optional)')
      .closest('.ant-form-item') as HTMLElement
    expect(field.querySelector('.ant-select-loading, .ant-select-arrow-loading')).not.toBeNull()
    fireEvent.mouseDown(screen.getByLabelText('Depends on (optional)'))
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) =>
          o.getAttribute('title'),
        ),
      ).toContain('3 · Theme 3'),
    )
    release()
    await waitFor(() =>
      expect(field.querySelector('.ant-select-loading, .ant-select-arrow-loading')).toBeNull(),
    )
  })

  it('keeps the Depends on labels when the list fails, and offers Reload phases', async () => {
    renderEdit(
      detail({ depends_on: [{ num: '3', title: 'Theme 3 — scope 3', status: 'DONE' }] }),
      { listFailures: 1 },
    )
    const dialog = await openEdit()
    const field = within(dialog)
      .getByLabelText('Depends on (optional)')
      .closest('.ant-form-item') as HTMLElement
    const reload = await within(field).findByRole('button', { name: 'Reload phases' })
    expect(within(field).getByText(/Couldn't load the phases to pick from\./)).toBeInTheDocument()
    // The selected dependency keeps its label from the phase's own links (the responsive tags
    // can't measure in jsdom, so read the option behind the tag).
    fireEvent.mouseDown(screen.getByLabelText('Depends on (optional)'))
    await waitFor(() =>
      expect(
        Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) =>
          o.getAttribute('title'),
        ),
      ).toEqual(['3 · Theme 3']),
    )
    const before = gets.filter((g) => g === '/phases?view=all').length
    fireEvent.click(reload)
    await waitFor(() =>
      expect(within(field).queryByRole('button', { name: 'Reload phases' })).toBeNull(),
    )
    expect(gets.filter((g) => g === '/phases?view=all').length).toBe(before + 1)
    expect(within(field).getByText('This phase starts when these are done.')).toBeInTheDocument()
  })

  it('says Blocks: no phase yet when nothing waits', async () => {
    renderEdit(detail())
    const dialog = await openEdit()
    expect(within(dialog).getByText('Blocks: no phase yet.')).toBeInTheDocument()
  })
})
