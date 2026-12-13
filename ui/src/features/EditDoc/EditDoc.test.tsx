import type { ReactNode } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useListDocTreeQuery, type DocPage, type DocTreeRow } from '@/entities/Doc'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken, trackerApi } from '@/shared/api'
import { ArchiveMenu, UnarchiveButton } from './ArchiveActions'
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

const openDialogs = () =>
  screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

const beforeUnloadPrevented = () => {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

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
      'conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs. Pick another path, like product/…',
    )
    // The generated root is reserved too (D-12), with the same message naming it.
    expect(validateDocForm({ ...base, path: 'generated/notes' }, 'create').path).toBe(
      'conventions/, tracker/, guides/ and generated/ are kept for the repo and generated docs. Pick another path, like product/…',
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

const SAVE = 'PUT /docs/pages/12'
const saved = (over: Partial<DocPage> = {}) =>
  json(200, { changed: true, page: docPage({ version: 2, revision: 2, ...over }) })

describe('DocEditor edit', () => {
  it('shows Edit {title}, Path and Kind read-only, and the change note field', () => {
    renderEditor({ mode: 'edit', page: docPage() })
    expect(screen.getByRole('heading', { level: 3, name: 'Edit Login flow' })).toBeInTheDocument()
    expect(screen.getByText('/docs/product/login-flow')).toBeInTheDocument()
    expect(screen.queryByLabelText('Path')).toBeNull()
    expect(screen.queryByRole('radiogroup', { name: 'Kind' })).toBeNull()
    expect(screen.getByText('Page')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Fixed the token example')).toBeInTheDocument()
    expect(field('Title').value).toBe('Login flow')
    expect(content().value).toBe('## Steps\n\nSign in.\n')
    expect(screen.getByRole('button', { name: 'Save page' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Stop editing' })).toBeInTheDocument()
  })

  it('Save page sends the form with the loaded revision and toasts the new version', async () => {
    routes[SAVE] = () => saved({ title: 'Login and logout' })
    const { onDone } = renderEditor({ mode: 'edit', page: docPage() })
    typeIn('Title', 'Login and logout')
    typeIn('What changed (optional)', 'Renamed')
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalledWith('product/login-flow'))
    expect(writes()).toEqual([
      {
        method: 'PUT',
        path: '/docs/pages/12',
        body: {
          title: 'Login and logout',
          body_md: '## Steps\n\nSign in.\n',
          status: null,
          superseded_by: null,
          spec_labels: [],
          visibility: 'team',
          change_note: 'Renamed',
          revision: 1,
        },
      },
    ])
    expect(await screen.findByText('Saved Login and logout as version 2.')).toBeInTheDocument()
  })

  it('an ADR sends its status, and clears superseded-by unless superseded', async () => {
    routes[SAVE] = () => saved({ kind: 'adr', status: 'superseded' })
    routes['GET /docs/tree'] = () =>
      json(200, { pages: [adrRow('product/adr/0002-use-postgres', 'Use Postgres')] })
    const { onDone } = renderEditor({
      mode: 'edit',
      page: docPage({ kind: 'adr', status: 'accepted', path: 'product/adr/0001-use-sqlite' }),
    })
    expect(screen.getByText('ADR')).toBeInTheDocument()
    await waitFor(() => expect(calls.some((c) => c.path === '/docs/tree')).toBe(true))
    fireEvent.mouseDown(screen.getByLabelText('Status'))
    fireEvent.click(await screen.findByTitle('Superseded'))
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(await screen.findByText('Pick the ADR that replaces this one.')).toBeInTheDocument()
    expect(writes()).toEqual([])
    fireEvent.mouseDown(screen.getByLabelText('Superseded by'))
    fireEvent.click(await screen.findByTitle('0002 · Use Postgres'))
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(writes()[0].body).toMatchObject({
      status: 'superseded',
      superseded_by: 'product/adr/0002-use-postgres',
    })
  })

  it('with nothing changed (the note alone) sends nothing, says so and closes', async () => {
    const { onCancel, onDone } = renderEditor({ mode: 'edit', page: docPage() })
    typeIn('What changed (optional)', 'Nothing really')
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(await screen.findByText('No changes to save.')).toBeInTheDocument()
    expect(onCancel).toHaveBeenCalled()
    expect(onDone).not.toHaveBeenCalled()
    expect(writes()).toEqual([])
  })

  it('a server answer of changed: false also says No changes to save', async () => {
    routes[SAVE] = () => json(200, { changed: false, page: docPage() })
    const { onCancel } = renderEditor({ mode: 'edit', page: docPage() })
    typeIn('Title', 'Login flow ')
    fireEvent.change(content(), { target: { value: '## Steps\n\nSign in.\n\n' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(await screen.findByText('No changes to save.')).toBeInTheDocument()
    expect(onCancel).toHaveBeenCalled()
  })

  it('stale_doc keeps the form, disables Save; Copy my text copies title and body; Reload page asks, then resets form and revision', async () => {
    let saves = 0
    routes[SAVE] = () => {
      saves += 1
      return saves === 1
        ? json(409, { detail: 'stale', code: 'stale_doc', revision: 5 })
        : saved({ version: 6, revision: 6 })
    }
    routes['GET /docs/pages/by-path/product/login-flow'] = () =>
      json(200, docPage({ title: 'Login flow v5', body_md: 'Their text', revision: 5, version: 5 }))
    const writeText = vi.fn(async () => {})
    stubClipboard(writeText)
    const { onDone } = renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.change(content(), { target: { value: 'My text' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(await screen.findByText('Someone else saved this page.')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Reload to see their version. Your text is still here; copy it first if you want to keep it.',
      ),
    ).toBeInTheDocument()
    expect(content().value).toBe('My text')
    expect(onDone).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: /Save page$/ })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Copy my text' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('Title: Login flow\n\nMy text'))
    expect(await screen.findByText('Your text is copied.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload page' }))
    // The form changed, so Reload asks first; Keep editing keeps everything.
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    expect(openDialogs()[0]).toHaveTextContent('Discard your changes?')
    fireEvent.click(within(openDialogs()[0]).getByRole('button', { name: 'Keep editing' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(content().value).toBe('My text')
    const staleAlert = screen.getByText('Someone else saved this page.').closest('.ant-alert')
    fireEvent.click(within(staleAlert as HTMLElement).getByRole('button', { name: 'Reload page' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    fireEvent.click(within(openDialogs()[0]).getByRole('button', { name: 'Reload page' }))
    await waitFor(() => expect(content().value).toBe('Their text'))
    expect(field('Title').value).toBe('Login flow v5')
    expect(screen.queryByText('Someone else saved this page.')).toBeNull()
    fireEvent.change(content(), { target: { value: 'Their text, and mine' } })
    // jsdom never ends the loading icon's leave motion, so the name keeps its "loading" prefix.
    fireEvent.click(screen.getByRole('button', { name: /Save page$/ }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect((writes()[1].body as { revision: number }).revision).toBe(5)
  })

  it.each([
    ['a repo page', 'repo'],
    ['a generated page', 'generated'],
  ])('doc_read_only on %s shows the read-only alert and only Back to page', async (_what, detail) => {
    // One copy for both sources (review IN-06): it never sends a generated page's reader to a
    // pull request, and the server's detail is not shown.
    routes[SAVE] = () => json(409, { detail, code: 'doc_read_only' })
    const { onCancel } = renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.change(content(), { target: { value: 'Changed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(
      await screen.findByText('This page is read-only here: it is maintained in a repository.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save page' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Stop editing' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Back to page' }))
    expect(onCancel).toHaveBeenCalled()
    expect(openDialogs()).toHaveLength(0)
  })

  it('Stop editing with changes asks first; Keep editing stays, Discard changes leaves', async () => {
    const { onCancel } = renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.change(content(), { target: { value: 'Changed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Stop editing' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const dialog = openDialogs()[0]
    expect(dialog).toHaveTextContent('Discard your changes?')
    expect(dialog).toHaveTextContent('What you typed on this page is lost.')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep editing' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(onCancel).not.toHaveBeenCalled()
    expect(content().value).toBe('Changed')
    fireEvent.click(screen.getByRole('button', { name: 'Stop editing' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const discard = within(openDialogs()[0]).getByRole('button', { name: 'Discard changes' })
    expect(discard.className).toMatch(/dangerous/)
    fireEvent.click(discard)
    await waitFor(() => expect(onCancel).toHaveBeenCalled())
  })

  it('Stop editing without changes leaves at once', () => {
    const { onCancel } = renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.click(screen.getByRole('button', { name: 'Stop editing' }))
    expect(onCancel).toHaveBeenCalled()
    expect(openDialogs()).toHaveLength(0)
  })

  it('Discard draft with a typed title asks first', async () => {
    const { onCancel } = renderEditor()
    typeIn('Title', 'Login flow')
    fireEvent.click(screen.getByRole('button', { name: 'Discard draft' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    expect(openDialogs()[0]).toHaveTextContent('Discard your changes?')
    expect(onCancel).not.toHaveBeenCalled()
  })

  it('guards a reload only while the form is dirty', () => {
    const { unmount } = renderEditor({ mode: 'edit', page: docPage() })
    expect(beforeUnloadPrevented()).toBe(false)
    fireEvent.change(content(), { target: { value: 'Changed' } })
    expect(beforeUnloadPrevented()).toBe(true)
    fireEvent.change(content(), { target: { value: '## Steps\n\nSign in.\n' } })
    expect(beforeUnloadPrevented()).toBe(false)
    fireEvent.change(content(), { target: { value: 'Changed' } })
    unmount()
    expect(beforeUnloadPrevented()).toBe(false)
  })

  it.each([
    ['invalid_doc_status', 'Status', 'ADRs need a status: proposed, accepted or superseded.'],
    ['invalid_spec_labels', 'Spec labels (optional)', 'Spec labels look like spec:login, up to 10 of them.'],
    ['invalid_doc_title', 'Title', 'Give the page a title, under 200 characters.'],
  ])('puts %s on its field', async (code, label, copy) => {
    routes[SAVE] = () => json(422, { detail: 'x', code })
    renderEditor({
      mode: 'edit',
      page: docPage({ kind: 'adr', status: 'accepted', path: 'product/adr/0001-x' }),
    })
    fireEvent.change(content(), { target: { value: 'Changed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    const message = await screen.findByText(new RegExp(copy.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')))
    const item = message.closest('.ant-form-item')
    expect(item).not.toBeNull()
    expect(within(item as HTMLElement).getByText(label)).toBeInTheDocument()
  })

  it('toasts a code with no field', async () => {
    routes[SAVE] = () => json(422, { detail: 'x', code: 'doc_too_long' })
    renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.change(content(), { target: { value: 'Changed' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    const toast = await screen.findByText('This page is too long. Split it into smaller pages.')
    expect(toast.closest('.ant-message')).not.toBeNull()
  })

  it('a save updates the cached page, so the view shows the new version at once', async () => {
    routes[SAVE] = () => saved({ body_md: 'New body' })
    const { store, onDone } = renderEditor({ mode: 'edit', page: docPage() })
    fireEvent.change(content(), { target: { value: 'New body' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    await act(async () => {})
    const cached = trackerApi.endpoints.getDocPage.select({ path: 'product/login-flow' })(
      store.getState() as never,
    )
    expect(cached.data?.body_md).toBe('New body')
  })
})

/** Subscribes to the tree, so an archive's invalidation shows up as a second tree request. */
const TreeProbe = () => {
  useListDocTreeQuery()
  return null
}

const renderArchive = (ui: ReactNode) => {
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
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <TreeProbe />
          {ui}
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const treeRequests = () => calls.filter((c) => c.method === 'GET' && c.path === '/docs/tree')

const openArchiveConfirm = async () => {
  fireEvent.click(screen.getByRole('button', { name: 'More actions for Login flow' }))
  fireEvent.click(await screen.findByText('Archive page'))
  await waitFor(() => expect(openDialogs()).toHaveLength(1))
  return openDialogs()[0]
}

describe('ArchiveMenu', () => {
  it('More holds one item, Archive page, and asks a non-destructive confirm; Keep page does nothing', async () => {
    renderArchive(<ArchiveMenu page={docPage()} />)
    const dialog = await openArchiveConfirm()
    expect(dialog).toHaveTextContent('Archive Login flow?')
    expect(dialog).toHaveTextContent(
      'It leaves the tree and search. Links to it keep working, and you can unarchive it from the page.',
    )
    const ok = within(dialog).getByRole('button', { name: 'Archive page' })
    expect(ok.className).not.toMatch(/dangerous/)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep page' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(writes()).toEqual([])
  })

  it('Archive page archives, toasts and refetches the tree', async () => {
    routes['POST /docs/pages/12/archive'] = () =>
      json(200, docPage({ archived: true, archived_at: '2026-11-08T16:00:00Z', revision: 2 }))
    renderArchive(<ArchiveMenu page={docPage()} />)
    await waitFor(() => expect(treeRequests()).toHaveLength(1))
    const dialog = await openArchiveConfirm()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Archive page' }))
    expect(await screen.findByText('Archived Login flow.')).toBeInTheDocument()
    expect(writes()).toEqual([{ method: 'POST', path: '/docs/pages/12/archive', body: undefined }])
    await waitFor(() => expect(treeRequests()).toHaveLength(2))
  })

  it('a failed archive toasts the error copy', async () => {
    routes['POST /docs/pages/12/archive'] = () =>
      json(409, { detail: 'repo', code: 'doc_read_only' })
    renderArchive(<ArchiveMenu page={docPage()} />)
    const dialog = await openArchiveConfirm()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Archive page' }))
    expect(
      await screen.findByText('This page is read-only here: it is maintained in a repository.'),
    ).toBeInTheDocument()
  })
})

describe('UnarchiveButton', () => {
  it('unarchives at once (no confirm), toasts and refetches the tree', async () => {
    routes['POST /docs/pages/12/unarchive'] = () => json(200, docPage({ revision: 3 }))
    renderArchive(
      <UnarchiveButton page={docPage({ archived: true, archived_at: '2026-11-08T16:00:00Z' })} />,
    )
    await waitFor(() => expect(treeRequests()).toHaveLength(1))
    fireEvent.click(screen.getByRole('button', { name: 'Unarchive page' }))
    expect(await screen.findByText('Login flow is back in the tree and search.')).toBeInTheDocument()
    expect(openDialogs()).toHaveLength(0)
    expect(writes()).toEqual([{ method: 'POST', path: '/docs/pages/12/unarchive', body: undefined }])
    await waitFor(() => expect(treeRequests()).toHaveLength(2))
  })

  it('a failed unarchive toasts the error copy', async () => {
    routes['POST /docs/pages/12/unarchive'] = () =>
      json(500, { detail: 'boom', code: 'internal_error' })
    renderArchive(<UnarchiveButton page={docPage({ archived: true })} />)
    fireEvent.click(screen.getByRole('button', { name: 'Unarchive page' }))
    await waitFor(() => expect(document.querySelector('.ant-message-error')).not.toBeNull())
  })
})

describe('DocEditor Content label (WR-05)', () => {
  it.each(['create', 'edit'] as const)('names the %s body textarea "Content"', (mode) => {
    renderEditor(mode === 'edit' ? { mode, page: docPage() } : { mode })
    const body = screen.getByLabelText('Content')
    expect(body).toBe(content())
    expect(body.tagName).toBe('TEXTAREA')
  })
})

describe('DocEditor stale save copy (WR-08)', () => {
  it('Copy my text includes the labels and the change note, not only the body', async () => {
    routes[SAVE] = () => json(409, { detail: 'stale', code: 'stale_doc', revision: 5 })
    const writeText = vi.fn(async () => {})
    stubClipboard(writeText)
    renderEditor({ mode: 'edit', page: docPage({ spec_labels: ['spec:login'] }) })
    typeIn('Title', 'Login flow v2')
    typeIn('What changed (optional)', 'Clarified steps')
    fireEvent.change(content(), { target: { value: 'Body' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Copy my text' }))
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        'Title: Login flow v2\nSpec labels: spec:login\nWhat changed: Clarified steps\n\nBody',
      ),
    )
  })

  it('Copy my text names a changed ADR status, superseded-by and visibility (R2 IN-06)', async () => {
    routes[SAVE] = () => json(409, { detail: 'stale', code: 'stale_doc', revision: 5 })
    routes['GET /docs/tree'] = () =>
      json(200, { pages: [adrRow('product/adr/0002-use-postgres', 'Use Postgres')] })
    const writeText = vi.fn(async () => {})
    stubClipboard(writeText)
    renderEditor({
      mode: 'edit',
      page: docPage({ kind: 'adr', status: 'accepted', path: 'product/adr/0001-use-sqlite' }),
    })
    await waitFor(() => expect(calls.some((c) => c.path === '/docs/tree')).toBe(true))
    fireEvent.mouseDown(screen.getByLabelText('Status'))
    fireEvent.click(await screen.findByTitle('Superseded'))
    fireEvent.mouseDown(screen.getByLabelText('Superseded by'))
    fireEvent.click(await screen.findByTitle('0002 · Use Postgres'))
    fireEvent.click(screen.getByText('Leads only'))
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Copy my text' }))
    await waitFor(() => expect(writeText).toHaveBeenCalled())
    const text = (writeText.mock.calls[0] as unknown as [string])[0]
    expect(text).toContain('Status: Superseded\nSuperseded by: product/adr/0002-use-postgres\nVisible to: Leads only\n')
  })

  it('Copy my text leaves out the status and visibility the lead did not change', async () => {
    routes[SAVE] = () => json(409, { detail: 'stale', code: 'stale_doc', revision: 5 })
    const writeText = vi.fn(async () => {})
    stubClipboard(writeText)
    renderEditor({ mode: 'edit', page: docPage({ kind: 'adr', status: 'accepted' }) })
    fireEvent.change(content(), { target: { value: 'Body' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Copy my text' }))
    await waitFor(() => expect(writeText).toHaveBeenCalledWith('Title: Login flow\n\nBody'))
  })
})
