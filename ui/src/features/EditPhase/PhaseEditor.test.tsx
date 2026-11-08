import { useState } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, Button, Form } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PhaseDetail, PhaseRow } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { CriteriaListEditor } from './CriteriaListEditor'
import { PhaseEditor } from './index'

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

const Where = () => <output aria-label="location">{useLocation().pathname}</output>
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
}

const makeStore = () => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(lead))
  return store
}

const mockApi = ({ list = [...ROWS, ...BACKLOG], labels = [], write }: Setup = {}, phaseReplies: PhaseDetail[] = []) => {
  const writeQueue = Array.isArray(write) ? [...write] : write ? [write] : []
  const phaseQueue = [...phaseReplies]
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    if (req.method === 'GET') {
      gets.push(`${path}${url.search}`)
      if (path === '/phases') return json(200, { phases: list })
      if (path === '/labels') return json(200, labels)
      if (path.startsWith('/phases/') && phaseQueue.length > 0) {
        const reply = phaseQueue.length > 1 ? phaseQueue.shift()! : phaseQueue[0]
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

  it('typing messaging in Spec labels adds spec:messaging', async () => {
    renderCreate({
      labels: ['spec:login', 'size:M'],
      write: { status: 201, body: detail({ num: '16' }) },
    })
    const dialog = await openCreate()
    await fillRequired()
    const input = screen.getByLabelText('Spec labels (optional)')
    fireEvent.mouseDown(input)
    fireEvent.change(input, { target: { value: 'messaging' } })
    fireEvent.keyDown(input, { key: 'Enter', code: 'Enter', keyCode: 13 })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create phase' }))
    await waitFor(() => expect(writes).toHaveLength(1))
    expect(writes[0].body).toMatchObject({ spec_labels: ['spec:messaging'] })
  })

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
    fireEvent.change(input, { target: { value: 'spec:Bad' } })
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
