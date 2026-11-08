import { useState } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App, Button } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { PhaseDetail, PhaseRow } from '@/entities/Phase'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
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
