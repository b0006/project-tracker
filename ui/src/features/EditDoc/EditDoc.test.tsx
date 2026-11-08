import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DocPage, DocTreeRow } from '@/entities/Doc'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DocEditor } from './DocEditor'
import {
  followPath,
  isUnchanged,
  parseNewDocQuery,
  toSpecLabel,
  validateDocForm,
  valuesFromPage,
  emptyDocForm,
  type DocFormValues,
} from './docForm'

class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver
const realGetComputedStyle = window.getComputedStyle
window.getComputedStyle = ((el: Element) => realGetComputedStyle(el)) as typeof getComputedStyle

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const docPage = (over: Partial<DocPage> = {}): DocPage => ({
  id: 12,
  path: 'product/login-flow',
  title: 'Login flow',
  source: 'team',
  kind: 'page',
  status: null,
  visibility: 'team',
  superseded_by: null,
  supersedes: [],
  spec_labels: [],
  body_md: '## Steps\n\nSign in.\n',
  sections: [{ anchor: 'steps', heading: 'Steps', level: 2 }],
  version: 1,
  revision: 1,
  author: { id: 1, name: 'Lena', username: 'lena' },
  updated_at: '2026-11-08T13:20:00Z',
  archived: false,
  archived_at: null,
  ...over,
} as DocPage)

const adrRow = (path: string, title: string): DocTreeRow => ({
  path,
  title,
  kind: 'adr',
  source: 'team',
  status: 'accepted',
  visibility: 'team',
  spec_labels: [],
  position: 0,
})

interface Call {
  method: string
  path: string
  body: unknown
}

const fetchMock = vi.fn()
const calls: Call[] = []
type Handler = (body: unknown) => Response
let routes: Record<string, Handler> = {}

beforeEach(() => {
  fetchMock.mockReset()
  calls.length = 0
  routes = {}
  vi.stubGlobal('fetch', fetchMock)
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.clone().text()
    const body = text ? JSON.parse(text) : undefined
    calls.push({ method: req.method, path, body })
    const handler = routes[`${req.method} ${path}`]
    if (handler) return handler(body)
    if (path === '/docs/tree') return json(200, { pages: [] })
    if (path === '/specs/progress') return json(200, { items: [] })
    return json(404, { detail: 'Not found', code: 'not_found' })
  })
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearAccessToken()
})

const writes = () => calls.filter((c) => c.method !== 'GET')

interface RenderOptions {
  mode?: 'create' | 'edit'
  page?: DocPage
  initial?: Partial<DocFormValues>
}

const renderEditor = ({ mode = 'create', page, initial }: RenderOptions = {}) => {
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
  const onDone = vi.fn()
  const onCancel = vi.fn()
  const utils = render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <DocEditor mode={mode} page={page} initial={initial} onDone={onDone} onCancel={onCancel} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { ...utils, store, onDone, onCancel }
}

const field = (label: string) => screen.getByLabelText(label) as HTMLInputElement
const typeIn = (label: string, value: string) =>
  fireEvent.change(field(label), { target: { value } })
const content = () => screen.getByPlaceholderText('Write in markdown…') as HTMLTextAreaElement

describe('docForm', () => {
  it('follows the title under the prefix, and keeps the prefix alone for a Cyrillic title', () => {
    expect(followPath('product/', 'Login flow')).toBe('product/login-flow')
    expect(followPath('product/adr/', '0021 Use SQLite')).toBe('product/adr/0021-use-sqlite')
    expect(followPath('product/', 'Вход в систему')).toBe('product/')
  })

  it('turns a typed label into a spec label', () => {
    expect(toSpecLabel('login')).toBe('spec:login')
    expect(toSpecLabel('spec:login')).toBe('spec:login')
  })

  it('mirrors the server rules with the UI-SPEC copy', () => {
    const base = { ...emptyDocForm(), title: 'Login flow', path: 'product/login-flow' }
    expect(validateDocForm(base, 'create')).toEqual({})
    expect(validateDocForm({ ...base, title: '  ' }, 'create').title).toBe('Give the page a title.')
    expect(validateDocForm({ ...base, title: 'x'.repeat(201) }, 'create').title).toBe(
      'Keep the title under 200 characters.',
    )
    expect(validateDocForm({ ...base, path: 'Product/Login' }, 'create').path).toBe(
      'Use lowercase letters, numbers and dashes, up to 4 parts separated by /.',
    )
    expect(validateDocForm({ ...base, path: 'a/b/c/d/e' }, 'create').path).toMatch(/up to 4 parts/)
    expect(validateDocForm({ ...base, path: 'product/' }, 'create').path).toMatch(/up to 4 parts/)
    expect(validateDocForm({ ...base, path: 'tracker/x' }, 'create').path).toBe(
      'conventions/, tracker/ and guides/ are kept for the repo docs. Pick another path, like product/…',
    )
    // Edit never checks the (read-only) path.
    expect(validateDocForm({ ...base, path: 'tracker/x' }, 'edit')).toEqual({})
    expect(validateDocForm({ ...base, specLabels: ['spec:Login'] }, 'create').specLabels).toBe(
      'Spec labels use lowercase letters, numbers and dashes after spec:, like spec:login.',
    )
    const eleven = Array.from({ length: 11 }, (_, i) => `spec:s${i}`)
    expect(validateDocForm({ ...base, specLabels: eleven }, 'create').specLabels).toBe(
      'A page can have up to 10 spec labels.',
    )
    const adr = { ...base, kind: 'adr' as const, status: 'superseded' as const }
    expect(validateDocForm(adr, 'create').supersededBy).toBe('Pick the ADR that replaces this one.')
    expect(validateDocForm({ ...adr, status: '' }, 'create').status).toBeDefined()
    expect(validateDocForm({ ...base, changeNote: 'x'.repeat(201) }, 'edit').changeNote).toBe(
      'Keep the change note under 200 characters.',
    )
  })

  it('counts title, body, status, superseded-by, labels and visibility as changes, never the note', () => {
    const loaded = valuesFromPage(docPage())
    expect(isUnchanged({ ...loaded, changeNote: 'Fixed the token example' }, loaded)).toBe(true)
    expect(isUnchanged({ ...loaded, title: 'Login' }, loaded)).toBe(false)
    expect(isUnchanged({ ...loaded, body: 'x' }, loaded)).toBe(false)
    expect(isUnchanged({ ...loaded, specLabels: ['spec:login'] }, loaded)).toBe(false)
    expect(isUnchanged({ ...loaded, visibility: 'lead' }, loaded)).toBe(false)
    const adr = valuesFromPage(docPage({ kind: 'adr', status: 'accepted' }))
    expect(isUnchanged({ ...adr, status: 'superseded', supersededBy: 'product/adr/0002-x' }, adr)).toBe(
      false,
    )
  })

  it('prefills a valid path or prefix and a valid spec label from the query, ignoring the rest', () => {
    expect(parseNewDocQuery('?path=product/&spec=spec:login')).toEqual({
      path: 'product/',
      specLabels: ['spec:login'],
    })
    expect(parseNewDocQuery('?path=product/new-thing')).toEqual({ path: 'product/new-thing' })
    expect(parseNewDocQuery('?spec=bad&path=tracker/')).toEqual({})
    expect(parseNewDocQuery('?path=Product/X&spec=spec:Login')).toEqual({})
    expect(parseNewDocQuery('?path=product/adr/')).toEqual({
      path: 'product/adr/',
      kind: 'adr',
      status: 'proposed',
    })
  })
})

describe('DocEditor create', () => {
  it('creates a page with the auto-followed path and lands on it', async () => {
    routes['POST /docs/pages'] = (body) =>
      json(201, docPage({ title: (body as { title: string }).title }))
    const { onDone } = renderEditor()
    expect(screen.getByRole('heading', { level: 3, name: 'New page' })).toBeInTheDocument()
    typeIn('Title', 'Login flow')
    expect(field('Path').value).toBe('product/login-flow')
    fireEvent.change(content(), { target: { value: '## Steps\n\nSign in.\n' } })
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledWith('product/login-flow'))
    expect(writes()).toEqual([
      {
        method: 'POST',
        path: '/docs/pages',
        body: {
          path: 'product/login-flow',
          title: 'Login flow',
          body_md: '## Steps\n\nSign in.\n',
          status: null,
          superseded_by: null,
          spec_labels: [],
          visibility: 'team',
        },
      },
    ])
    expect(await screen.findByText('Created Login flow.')).toBeInTheDocument()
  })

  it('keeps only the prefix for a Cyrillic title, so the lead types the path', async () => {
    renderEditor()
    typeIn('Title', 'Вход в систему')
    expect(field('Path').value).toBe('product/')
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    expect(
      await screen.findByText(
        'Use lowercase letters, numbers and dashes, up to 4 parts separated by /.',
      ),
    ).toBeInTheDocument()
    expect(writes()).toEqual([])
  })

  it('stops following the title once the path is typed in', () => {
    renderEditor()
    typeIn('Title', 'Login')
    typeIn('Path', 'product/sign-in')
    typeIn('Title', 'Login flow')
    expect(field('Path').value).toBe('product/sign-in')
  })

  it('sends visibility lead for Leads only', async () => {
    routes['POST /docs/pages'] = () => json(201, docPage({ visibility: 'lead' }))
    const { onDone } = renderEditor()
    expect(
      screen.getByText('Leads only pages are hidden from members everywhere.'),
    ).toBeInTheDocument()
    typeIn('Title', 'Login flow')
    fireEvent.click(screen.getByText('Leads only'))
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect((writes()[0].body as { visibility: string }).visibility).toBe('lead')
  })

  it('has no Attach file row in the content editor', () => {
    renderEditor()
    expect(content()).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Attach file/ })).toBeNull()
    expect(
      screen.getByText('Markdown. Headings become sections with their own links. Images by URL only.'),
    ).toBeInTheDocument()
  })

  it('asks for a title before sending anything', async () => {
    renderEditor()
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    expect(await screen.findByText('Give the page a title.')).toBeInTheDocument()
    expect(writes()).toEqual([])
  })

  it('ADR moves the untouched prefix to product/adr/ and sends a proposed status', async () => {
    routes['POST /docs/pages'] = () => json(201, docPage({ kind: 'adr', status: 'proposed' }))
    const { onDone } = renderEditor()
    typeIn('Title', '0021 Use SQLite')
    fireEvent.click(screen.getByText('ADR'))
    expect(field('Path').value).toBe('product/adr/0021-use-sqlite')
    expect(screen.getByLabelText('Status')).toBeInTheDocument()
    expect(screen.getByText('Proposed')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Page'))
    expect(field('Path').value).toBe('product/0021-use-sqlite')
    fireEvent.click(screen.getByText('ADR'))
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(writes()[0].body).toMatchObject({
      path: 'product/adr/0021-use-sqlite',
      status: 'proposed',
      superseded_by: null,
    })
  })

  it('prefills the spec label and starts an ADR under product/adr/', () => {
    renderEditor({ initial: parseNewDocQuery('?path=product/adr/&spec=spec:login') })
    expect(field('Path').value).toBe('product/adr/')
    expect(screen.getByText('spec:login')).toBeInTheDocument()
    expect(screen.getByLabelText('Status')).toBeInTheDocument()
  })

  it('keeps a full path from the query as typed (Create this page)', () => {
    renderEditor({ initial: parseNewDocQuery('?path=product/new-thing') })
    typeIn('Title', 'Something else')
    expect(field('Path').value).toBe('product/new-thing')
  })

  it('typing login in Spec labels adds spec:login', async () => {
    routes['POST /docs/pages'] = () => json(201, docPage())
    const { onDone } = renderEditor()
    typeIn('Title', 'Login flow')
    const labels = field('Spec labels (optional)')
    fireEvent.mouseDown(labels)
    // The comma is a token separator: the typed label is added as it is entered.
    fireEvent.change(labels, { target: { value: 'login,' } })
    await waitFor(() => expect(screen.getByText('spec:login')).toBeInTheDocument())
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect((writes()[0].body as { spec_labels: string[] }).spec_labels).toEqual(['spec:login'])
  })

  it('offers the other ADRs as NNNN · Title when Superseded', async () => {
    routes['GET /docs/tree'] = () =>
      json(200, { pages: [adrRow('product/adr/0002-use-postgres', 'Use Postgres')] })
    renderEditor({ initial: parseNewDocQuery('?path=product/adr/') })
    await waitFor(() => expect(calls.some((c) => c.path === '/docs/tree')).toBe(true))
    const status = screen.getByLabelText('Status')
    fireEvent.mouseDown(status)
    fireEvent.click(await screen.findByTitle('Superseded'))
    const supersededBy = await screen.findByLabelText('Superseded by')
    fireEvent.mouseDown(supersededBy)
    expect(await screen.findByTitle('0002 · Use Postgres')).toBeInTheDocument()
  })

  it('Preview renders the body as the page will, and says when there is nothing yet', async () => {
    renderEditor()
    fireEvent.click(screen.getByText('Preview'))
    expect(screen.getByText('Nothing to preview yet.')).toBeInTheDocument()
    fireEvent.click(screen.getByText('Write'))
    fireEvent.change(content(), { target: { value: '## Steps\n\n<script>alert(1)</script>Sign in.' } })
    fireEvent.click(screen.getByText('Preview'))
    const preview = screen.getByTestId('doc-preview')
    expect(within(preview).getByRole('heading', { level: 2, name: /Steps/ })).toHaveAttribute(
      'id',
      'steps',
    )
    expect(preview.querySelector('script')).toBeNull()
    expect(within(preview).queryByRole('button', { name: /Copy link/ })).toBeNull()
  })

  it('shows doc_path_taken on Path with an Open link', async () => {
    routes['POST /docs/pages'] = () =>
      json(409, { detail: 'A page already has this path.', code: 'doc_path_taken' })
    renderEditor()
    typeIn('Title', 'Login flow')
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    expect(
      await screen.findByText('A page already has this path. Open it, or pick another path.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open /docs/product/login-flow' })).toHaveAttribute(
      'href',
      '/docs/product/login-flow',
    )
  })

  it('Discard draft leaves at once when nothing was typed', () => {
    const { onCancel } = renderEditor()
    fireEvent.click(screen.getByRole('button', { name: 'Discard draft' }))
    expect(onCancel).toHaveBeenCalled()
  })
})
