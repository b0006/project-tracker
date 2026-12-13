import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocPage, DocTreeRow } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { DocView } from './DocView'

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

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const page = (over: Partial<DocPage> = {}): DocPage => ({
  id: 7,
  path: 'tracker/architecture',
  title: 'Architecture: Project Tracker',
  source: 'repo',
  kind: 'page',
  status: null,
  visibility: 'team',
  superseded_by: null,
  supersedes: [],
  spec_labels: [],
  body_md: '# Architecture: Project Tracker\n\n## Data model\n\nTables.\n',
  sections: [],
  version: 3,
  revision: 3,
  author: null,
  updated_at: '2026-11-08T13:20:00Z',
  archived: false,
  archived_at: null,
  ...over,
})

// jsdom cannot run mermaid's renderer; the loader's dynamic import gets this mock (as in 11-01's
// MermaidBlock tests). mermaid.contract.test.ts checks the real parser.
const mermaidMock = vi.hoisted(() => ({
  initialize: vi.fn(),
  render: vi.fn(async () => ({ svg: '<svg data-testid="mmd-generated"></svg>' })),
}))
vi.mock('mermaid', () => ({ default: mermaidMock }))

const fetchMock = vi.fn()
const requests: string[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearAccessToken()
  window.history.replaceState(null, '', '/')
})

/**
 * Each call to the page endpoint takes the next response; the last one repeats. The tree (read
 * for the breadcrumb labels) answers `tree` and never takes a page response.
 */
const renderView = (
  path: string,
  responses: (() => Response | Promise<Response>)[],
  tree: DocTreeRow[] = [],
  url = '/',
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 4,
      username: 'max',
      name: 'Max',
      role: 'member',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  let calls = 0
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(url)
    if (url === '/docs/tree') return json(200, { pages: tree })
    // The page's own sections (Comments, Linked from tickets) answer empty here.
    if (/^\/docs\/pages\/\d+\/(comments|linked-from)$/.test(url)) return json(200, { items: [] })
    const next = responses[Math.min(calls, responses.length - 1)]
    calls += 1
    return next()
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          <DocView path={path} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('DocView states', () => {
  it('shows the page skeleton (a title and 8 rows) while the page loads', () => {
    const { container } = renderView('tracker/architecture', [() => new Promise<Response>(() => {})])
    const skeleton = container.querySelector('.ant-skeleton.ant-skeleton-active')
    expect(skeleton).not.toBeNull()
    expect(skeleton?.querySelector('.ant-skeleton-title')).not.toBeNull()
    expect(skeleton?.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(8)
  })

  it('says it could not load the page on a 500, and Reload page fetches again', async () => {
    renderView('tracker/architecture', [
      () => json(500, { detail: 'boom', code: 'internal_error' }),
      () => json(200, page()),
    ])
    expect(await screen.findByText("Couldn't load this page.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload page' }))
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
    expect(requests.filter((r) => r === '/docs/pages/by-path/tracker/architecture')).toHaveLength(2)
  })

  it.each([
    ['not_found', 404],
    ['invalid_doc_path', 422],
  ])('shows No page here for a %s answer', async (code, status) => {
    renderView('product/login', [() => json(status, { detail: 'nope', code })])
    expect(await screen.findByText('No page here')).toBeInTheDocument()
    const subTitle = screen.getByText(/There's no doc at/)
    expect(subTitle).toHaveTextContent(
      "There's no doc at /docs/product/login. It may have moved, or the link has a typo.",
    )
    expect(within(subTitle).getByText('/docs/product/login').tagName).toBe('CODE')
    const goToDocs = screen.getByRole('link', { name: 'Go to Docs' })
    expect(goToDocs).toHaveAttribute('href', '/docs')
    expect(goToDocs).toHaveClass('ant-btn-primary')
    expect(screen.queryByText("Couldn't load this page.")).toBeNull()
  })
})

describe('DocView title rule', () => {
  it('uses the body h1 as the title and synthesizes nothing', async () => {
    renderView('tracker/architecture', [() => json(200, page())])
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    const h1s = screen.getAllByRole('heading', { level: 1 })
    expect(h1s).toHaveLength(1)
    expect(h1s[0]).toHaveTextContent('Architecture: Project Tracker')
    expect(h1s[0]).toHaveAttribute('id', 'architecture-project-tracker')
  })

  it.each([
    ['a tab after #', '#\tArchitecture: Project Tracker\n\nText.\n', 'Architecture: Project Tracker'],
    ['a setext h1', 'Architecture: Project Tracker\n=====\n\nText.\n', 'Architecture: Project Tracker'],
    ['leading blank lines', '\n\n# Architecture: Project Tracker\n\nText.\n', 'Architecture: Project Tracker'],
    ['a bare # with lines after it (R2 IN-07)', '#\n\nText.\n', ''],
    ['a CRLF setext h1 (R2 IN-07)', 'Architecture: Project Tracker\r\n===\r\n\r\nText.\r\n', 'Architecture: Project Tracker'],
  ])('takes %s as the body h1: one h1 only (IN-03)', async (_name, body_md, text) => {
    renderView('tracker/architecture', [() => json(200, page({ body_md }))])
    await screen.findByText('Text.')
    const h1s = screen.getAllByRole('heading', { level: 1 })
    expect(h1s).toHaveLength(1)
    expect(h1s[0]).toHaveTextContent(text)
  })

  it.each([
    ['a fenced # line', '```bash\n# not a heading\n```\n\nText.\n'],
    ['an indented code # line', '    # not a heading\n\nText.\n'],
    ['#hashtag text', '#hashtag first\n\nText.\n'],
    ['a fence opener over === (R2 IN-07)', '```\n===\n```\n\nText.\n'],
    ['a tilde fence opener over === (R2 IN-07)', '~~~\n===\n~~~\n\nText.\n'],
  ])('synthesizes the title above %s (IN-03)', async (_name, body_md) => {
    renderView('tracker/architecture', [() => json(200, page({ body_md }))])
    await screen.findByText('Text.')
    const h1s = screen.getAllByRole('heading', { level: 1 })
    expect(h1s).toHaveLength(1)
    expect(h1s[0]).toHaveTextContent('Architecture: Project Tracker')
    expect(h1s[0]).not.toHaveAttribute('id')
  })

  it('synthesizes one 24/600 title above a body with no leading h1, with no Copy link', async () => {
    renderView('product/login', [
      () =>
        json(
          200,
          page({
            path: 'product/login',
            title: 'Login <b>spec</b>',
            source: 'team',
            body_md: '## Overview\n\nThe login flow.\n',
          }),
        ),
    ])
    const title = await screen.findByRole('heading', { level: 1 })
    expect(title).toHaveTextContent('Login <b>spec</b>')
    expect(title.querySelector('b')).toBeNull()
    expect(title).toHaveAttribute('tabindex', '-1')
    expect(title).not.toHaveAttribute('id')
    expect(within(title).queryByRole('button')).toBeNull()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    // The title comes first, then the body.
    const overview = screen.getByRole('heading', { level: 2, name: /^Overview/ })
    expect(title.compareDocumentPosition(overview) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})

describe('DocView document.title', () => {
  it('names the page and restores the previous title on unmount', async () => {
    document.title = 'Before'
    const { unmount } = renderView('tracker/architecture', [() => json(200, page())])
    await waitFor(() =>
      expect(document.title).toBe(`Architecture: Project Tracker · Docs · ${APP_NAME}`),
    )
    unmount()
    expect(document.title).toBe('Before')
  })
})

const ADR_0006 = 'tracker/adr/0006-mcp-tool-budget'
const ADR_0016 = 'tracker/adr/0016-worker-container-and-migrate-one-shot'

const adrPage = (over: Partial<DocPage> = {}) =>
  page({
    path: ADR_0016,
    title: 'Worker container and migrate one-shot',
    kind: 'adr',
    status: 'accepted',
    body_md: '# 0016. Worker container and migrate one-shot\n\n## Context\n\nText.\n',
    ...over,
  })

/** The text of the page chrome above the title (breadcrumb, banners, meta, supersedes line). */
const findMeta = async () => screen.findByTestId('doc-meta')

describe('DocView meta row', () => {
  it('reads Synced from the repo {timestamp} with the RepoTag on a repo page', async () => {
    renderView('tracker/architecture', [() => json(200, page())])
    const meta = await findMeta()
    expect(
      within(meta).getByText(`Synced from the repo ${formatTimestamp('2026-11-08T13:20:00Z')}`),
    ).toBeInTheDocument()
    expect(within(meta).getByText('Maintained in the repo')).toBeInTheDocument()
    expect(within(meta).queryByText(/^Updated /)).toBeNull()
  })

  it('shows the repo tag tooltip on hover', async () => {
    renderView('tracker/architecture', [() => json(200, page())])
    const meta = await findMeta()
    fireEvent.mouseEnter(within(meta).getByText('Maintained in the repo'))
    expect(
      await screen.findByText(
        'This page is synced from the repo on every release. Change it with a pull request.',
      ),
    ).toBeInTheDocument()
  })

  it('reads Updated {timestamp} by {Name} on a team page, with no repo tag', async () => {
    renderView('product/login', [
      () =>
        json(
          200,
          page({
            path: 'product/login',
            title: 'Login',
            source: 'team',
            author: { id: 2, username: 'ivan', name: 'Ivan Petrov' },
            updated_at: '2026-11-06T09:05:00Z',
            body_md: '## Overview\n',
          }),
        ),
    ])
    const meta = await findMeta()
    expect(
      within(meta).getByText(`Updated ${formatTimestamp('2026-11-06T09:05:00Z')} by Ivan Petrov`),
    ).toBeInTheDocument()
    expect(within(meta).queryByText('Maintained in the repo')).toBeNull()
  })

  it('shows the Lead only tag on a lead-only page', async () => {
    renderView('lead/plans', [
      () =>
        json(
          200,
          page({ path: 'lead/plans', title: 'Plans', source: 'team', visibility: 'lead', body_md: 'x' }),
        ),
    ])
    expect(within(await findMeta()).getByText('Lead only')).toBeInTheDocument()
  })

  it('links each spec label to the board filtered by it', async () => {
    renderView('product/login', [
      () =>
        json(
          200,
          page({
            path: 'product/login',
            title: 'Login',
            source: 'team',
            spec_labels: ['spec:login', 'spec:sign-up'],
            body_md: 'x',
          }),
        ),
    ])
    const meta = await findMeta()
    expect(within(meta).getByRole('link', { name: 'spec:login' })).toHaveAttribute(
      'href',
      '/board?label=spec%3Alogin',
    )
    expect(within(meta).getByRole('link', { name: 'spec:sign-up' })).toHaveAttribute(
      'href',
      '/board?label=spec%3Asign-up',
    )
  })

  it('shows the ADR status tag on an ADR', async () => {
    renderView(ADR_0016, [() => json(200, adrPage())])
    const meta = await findMeta()
    expect(within(meta).getByText('Accepted')).toBeInTheDocument()
    expect(within(meta).getByText('Accepted').closest('.ant-tag')).toHaveClass(
      'ant-tag-success',
    )
  })
})

describe('DocView supersede links', () => {
  it('shows Superseded by {NNNN Title}. linking to the superseding ADR', async () => {
    renderView(ADR_0006, [
      () =>
        json(
          200,
          adrPage({
            path: ADR_0006,
            title: 'MCP tool budget',
            status: 'superseded',
            superseded_by: { path: ADR_0016, title: 'Worker container and migrate one-shot' },
          }),
        ),
    ])
    const meta = await findMeta()
    const alerts = within(meta).getAllByRole('alert')
    // A tracker/ ADR also carries the Deprecated banner.
    expect(alerts.some((a) => a.textContent?.startsWith('Deprecated:'))).toBe(true)
    const alert = alerts.find((a) => a.textContent?.includes('Superseded by'))!
    expect(alert).toHaveTextContent('Superseded by 0016 Worker container and migrate one-shot.')
    expect(within(alert).getByRole('link')).toHaveAttribute('href', `/docs/${ADR_0016}`)
    expect(within(meta).getByText('Superseded')).toBeInTheDocument()
  })

  it('shows Supersedes {links}. on an ADR that supersedes others', async () => {
    renderView(ADR_0016, [
      () =>
        json(
          200,
          adrPage({
            supersedes: [
              { path: ADR_0006, title: 'MCP tool budget' },
              { path: 'tracker/adr/0005-create-all', title: 'Tests build the schema' },
            ],
          }),
        ),
    ])
    const meta = await findMeta()
    const line = within(meta).getByText(/^Supersedes/)
    expect(line).toHaveTextContent('Supersedes 0006 MCP tool budget, 0005 Tests build the schema.')
    expect(within(line).getByRole('link', { name: '0006 MCP tool budget' })).toHaveAttribute(
      'href',
      `/docs/${ADR_0006}`,
    )
    const supersededAlerts = within(meta)
      .queryAllByRole('alert')
      .filter((a) => a.textContent?.includes('Superseded by'))
    expect(supersededAlerts).toEqual([])
  })
})

describe('DocView breadcrumb', () => {
  it('reads the group and folder labels with no links', async () => {
    renderView(ADR_0016, [() => json(200, adrPage())])
    const crumbs = await screen.findByRole('navigation', { name: 'Breadcrumb' })
    await waitFor(() =>
      expect(crumbs).toHaveTextContent('Tracker architecture›ADRs'),
    )
    expect(within(crumbs).queryByRole('link')).toBeNull()
  })

  it('labels a team folder by the page at that path', async () => {
    renderView(
      'product/login/api',
      [() => json(200, page({ path: 'product/login/api', title: 'API', source: 'team', body_md: 'x' }))],
      [
        {
          path: 'product/login',
          title: 'Login spec',
          kind: 'page',
          source: 'team',
          status: null,
          visibility: 'team',
          spec_labels: [],
          position: 0,
        },
      ],
    )
    const crumbs = await screen.findByRole('navigation', { name: 'Breadcrumb' })
    await waitFor(() => expect(crumbs).toHaveTextContent('Product architecture›Login spec'))
    expect(crumbs).not.toHaveTextContent('Deprecated')
    expect(screen.queryByText(/^Deprecated: this page describes the tracker/)).toBeNull()
  })
})

const MCP_TOKEN = '1-получите-личный-токен'
const setupPage = (over: Partial<DocPage> = {}) =>
  page({
    path: 'guides/mcp-setup',
    title: 'Подключение MCP',
    body_md:
      '# Подключение MCP\n\n## 1. Получите личный токен\n\nТокен.\n\n### Где он\n\nSettings.\n\n#### Мелочь\n\nx\n',
    sections: [
      { anchor: 'подключение-mcp', heading: 'Подключение MCP', level: 1 },
      { anchor: MCP_TOKEN, heading: '1. Получите личный токен', level: 2 },
      { anchor: 'где-он', heading: 'Где он', level: 3 },
      { anchor: 'мелочь', heading: 'Мелочь', level: 4 },
    ],
    ...over,
  })

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  const spy = vi.fn(writeText)
  Object.defineProperty(navigator, 'clipboard', { value: { writeText: spy }, configurable: true })
  return spy
}

describe('DocView Copy link', () => {
  it('puts a named Copy link button in every h1-h4, after the heading text', async () => {
    renderView('guides/mcp-setup', [() => json(200, setupPage())])
    const h2 = await screen.findByRole('heading', { level: 2, name: /^1\. Получите личный токен/ })
    const button = within(h2).getByRole('button', { name: 'Copy link to 1. Получите личный токен' })
    expect(button).toHaveClass('doc-heading-link')
    for (const [level, name] of [
      [1, 'Подключение MCP'],
      [3, 'Где он'],
      [4, 'Мелочь'],
    ] as const) {
      const heading = screen.getByRole('heading', { level, name: new RegExp(`^${name}`) })
      expect(within(heading).getByRole('button', { name: `Copy link to ${name}` })).toBeInTheDocument()
    }
  })

  it('shows the Copy link tooltip', async () => {
    renderView('tracker/architecture', [() => json(200, page())])
    const button = await screen.findByRole('button', { name: 'Copy link to Data model' })
    fireEvent.mouseEnter(button)
    expect(await screen.findByText('Copy link')).toBeInTheDocument()
  })

  it('copies the absolute, percent-encoded link, sets the hash and says so', async () => {
    const writeText = stubClipboard(async () => {})
    const replaceState = vi.spyOn(window.history, 'replaceState')
    renderView('guides/mcp-setup', [() => json(200, setupPage())])
    fireEvent.click(
      await screen.findByRole('button', { name: 'Copy link to 1. Получите личный токен' }),
    )
    const encoded = encodeURIComponent(MCP_TOKEN)
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        `${window.location.origin}/docs/guides/mcp-setup#${encoded}`,
      ),
    )
    expect(replaceState).toHaveBeenCalled()
    expect(window.location.hash).toBe(`#${encoded}`)
    expect(
      await screen.findByText('Link copied. Paste it into a ticket to link this section.'),
    ).toBeInTheDocument()
  })

  it('says the copy failed when the clipboard refuses, and still sets the hash', async () => {
    stubClipboard(async () => {
      throw new DOMException('denied', 'NotAllowedError')
    })
    renderView('tracker/architecture', [() => json(200, page())])
    fireEvent.click(await screen.findByRole('button', { name: 'Copy link to Data model' }))
    expect(
      await screen.findByText("Couldn't copy the link. Copy it from the address bar instead."),
    ).toBeInTheDocument()
    expect(window.location.hash).toBe('#data-model')
  })
})

describe('DocView deep links', () => {
  it('scrolls to and focuses the heading of a percent-encoded Cyrillic hash', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderView(
      'guides/mcp-setup',
      [() => json(200, setupPage())],
      [],
      `/docs/guides/mcp-setup#${encodeURIComponent(MCP_TOKEN)}`,
    )
    const heading = await screen.findByRole('heading', { level: 2, name: /^1\. Получите/ })
    await waitFor(() => expect(document.activeElement).toBe(heading))
    expect(scroll).toHaveBeenCalled()
    expect(scroll.mock.contexts.at(-1)).toBe(heading)
    // Instant: no smooth-scroll options.
    expect(scroll.mock.calls.at(-1)).toEqual([])
    expect(screen.queryByText(/That section isn't on this page anymore/)).toBeNull()
  })

  it('ignores a hash with a malformed escape and throws nothing', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderView('tracker/architecture', [() => json(200, page())], [], '/docs/tracker/architecture#%E0%A4%A')
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(scroll).not.toHaveBeenCalled()
    expect(screen.queryByText(/That section isn't on this page anymore/)).toBeNull()
  })

  it('says the section is gone when the hash names no heading, and closes', async () => {
    renderView('tracker/architecture', [() => json(200, page())], [], '/docs/tracker/architecture#renamed-section')
    const notice = await screen.findByText(
      "That section isn't on this page anymore. It may have been renamed; the outline lists the current ones.",
    )
    // Among the page chrome banners.
    expect(within(screen.getByTestId('doc-meta')).getByText(/That section isn't/)).toBe(notice)
    fireEvent.click(screen.getByRole('button', { name: /close/i }))
    await waitFor(() => expect(screen.queryByText(/That section isn't on this page anymore/)).toBeNull())
  })

  it('a footnote hash gets no notice, a stale user-content- hash still does (R2 IN-03)', async () => {
    const view = renderView(
      'tracker/architecture',
      [() => json(200, page())],
      [],
      '/docs/tracker/architecture#user-content-Doc-fn-1',
    )
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(screen.queryByText(/That section isn't on this page anymore/)).toBeNull()
    view.unmount()
    renderView(
      'tracker/architecture',
      [() => json(200, page())],
      [],
      '/docs/tracker/architecture#user-content-fn-1',
    )
    expect(await screen.findByText(/That section isn't on this page anymore/)).toBeInTheDocument()
  })

  it('focuses the page title when a page opens without a hash', async () => {
    renderView('tracker/architecture', [() => json(200, page())])
    const title = await screen.findByRole('heading', { level: 1 })
    await waitFor(() => expect(document.activeElement).toBe(title))
  })
})

/** A lead or member on one page, answered by `METHOD /path` routes (the tree, spec progress, the
 * comments and the linked-from tickets answer empty unless given). */
const renderAs = (
  role: 'lead' | 'member',
  path: string,
  routes: Record<string, (req: Request) => Response | Promise<Response>>,
  version?: number,
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'lena',
      name: 'Lena',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push(`${req.method} ${url}`)
    const handler = routes[`${req.method} ${url}`]
    if (handler) return handler(req)
    if (url === '/docs/tree') return json(200, { pages: [] })
    if (url === '/specs/progress') return json(200, { items: [] })
    if (/^\/docs\/pages\/\d+\/(comments|linked-from)$/.test(url)) return json(200, { items: [] })
    return json(404, { detail: 'Not found', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/']}>
        <App>
          <DocView path={path} version={version} />
          <LocationProbe />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const LocationProbe = () => {
  const location = useLocation()
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>
}

const teamPage = (over: Partial<DocPage> = {}) =>
  page({
    id: 12,
    path: 'product/login-flow',
    title: 'Login flow',
    source: 'team',
    body_md: '## Steps\n\nSign in.\n',
    sections: [{ anchor: 'steps', heading: 'Steps', level: 2 }],
    version: 1,
    revision: 1,
    author: { id: 1, name: 'Lena', username: 'lena' },
    ...over,
  })

describe('DocView edit (lead)', () => {
  it('a lead sees Edit on a team page and edits it in place, returning to the saved version', async () => {
    let current = teamPage()
    renderAs('lead', 'product/login-flow', {
      'GET /docs/pages/by-path/product/login-flow': () => json(200, current),
      'PUT /docs/pages/12': () => {
        current = teamPage({ body_md: '## Steps\n\nSign in, then out.\n', version: 2, revision: 2 })
        return json(200, { changed: true, page: current })
      },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    expect(screen.getByRole('heading', { level: 3, name: 'Edit Login flow' })).toBeInTheDocument()
    expect(screen.queryByTestId('doc-meta')).toBeNull()
    fireEvent.change(screen.getByPlaceholderText('Write in markdown…'), {
      target: { value: '## Steps\n\nSign in, then out.\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save page' }))
    expect(await screen.findByText('Saved Login flow as version 2.')).toBeInTheDocument()
    expect(await screen.findByText('Sign in, then out.')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { level: 3, name: 'Edit Login flow' })).toBeNull()
  })

  it('Stop editing returns to the page view', async () => {
    renderAs('lead', 'product/login-flow', {
      'GET /docs/pages/by-path/product/login-flow': () => json(200, teamPage()),
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    fireEvent.click(screen.getByRole('button', { name: 'Stop editing' }))
    expect(await screen.findByTestId('doc-meta')).toBeInTheDocument()
    const edit = screen.getByRole('button', { name: 'Edit' })
    // Focus goes back to Edit, never to the body (IN-06).
    await waitFor(() => expect(document.activeElement).toBe(edit))
  })

  it('a lead sees no Edit on a repo page', async () => {
    renderAs('lead', 'tracker/architecture', {
      'GET /docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    await screen.findByTestId('doc-meta')
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  })

  it('a member sees no Edit on a team page', async () => {
    renderAs('member', 'product/login-flow', {
      'GET /docs/pages/by-path/product/login-flow': () => json(200, teamPage()),
    })
    await screen.findByTestId('doc-meta')
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
  })
})

const GENERATED_AT = '2026-11-14T03:10:00Z'

/** The generated schema page (Phase 11): authorless, under `generated/`, with an ER diagram. */
const generatedPage = (over: Partial<DocPage> = {}) =>
  page({
    id: 30,
    path: 'generated/db-schema',
    title: 'Database schema',
    source: 'generated',
    author: null,
    body_md: '# Database schema\n\n```mermaid\nerDiagram\n  User ||--o{ Message : author\n```\n',
    updated_at: GENERATED_AT,
    ...over,
  })

const GENERATED_GET = 'GET /docs/pages/by-path/generated/db-schema'

/** The Generated tag (the breadcrumb above it reads `Generated` too: the group's label). */
const generatedTag = (meta: HTMLElement) => {
  const tag = within(meta)
    .getAllByText('Generated')
    .find((el) => el.closest('.ant-tag') !== null)
  expect(tag).toBeDefined()
  return tag!.closest('.ant-tag') as HTMLElement
}

describe('DocView generated page (Phase 11)', () => {
  it('test tracer: a generated page shows its tag and source and no edit actions', async () => {
    renderAs('lead', 'generated/db-schema', { [GENERATED_GET]: () => json(200, generatedPage()) })
    const meta = await screen.findByTestId('doc-meta')
    expect(
      within(meta).getByText(`Generated from the schema ${formatTimestamp(GENERATED_AT)}`),
    ).toBeInTheDocument()
    expect(generatedTag(meta)).toBeInTheDocument()
    expect(within(meta).queryByText('Maintained in the repo')).toBeNull()
    expect(within(meta).queryByText(/^Synced from the repo/)).toBeNull()
    expect(within(meta).queryByText(/^Updated /)).toBeNull()
    // History only: a generated page changes through the product's schema, never here.
    const buttons = within(meta)
      .getAllByRole('button')
      .map((b) => b.getAttribute('aria-label') ?? b.textContent)
    expect(buttons).toEqual(['History'])
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('button', { name: /^More actions/ })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Unarchive page' })).toBeNull()
    // The fence goes through MermaidBlock and shows mermaid's svg.
    const svg = await screen.findByTestId('mmd-generated')
    expect(screen.getByRole('img', { name: 'Diagram' })).toContainElement(svg)
    expect(mermaidMock.render).toHaveBeenCalled()
  })

  it('opens the Generated tooltip on focus', async () => {
    renderAs('member', 'generated/db-schema', { [GENERATED_GET]: () => json(200, generatedPage()) })
    const meta = await screen.findByTestId('doc-meta')
    fireEvent.focus(generatedTag(meta).closest('[tabindex="0"]')!)
    expect(
      await screen.findByText(
        "This page is generated from the product's schema.prisma. Change the schema in its repository; the tracker refreshes this page.",
      ),
    ).toBeInTheDocument()
  })

  it('a member sees the tag and the meta line and no lead actions', async () => {
    renderAs('member', 'generated/db-schema', { [GENERATED_GET]: () => json(200, generatedPage()) })
    const meta = await screen.findByTestId('doc-meta')
    expect(generatedTag(meta)).toBeInTheDocument()
    expect(
      within(meta).getByText(`Generated from the schema ${formatTimestamp(GENERATED_AT)}`),
    ).toBeInTheDocument()
    expect(within(meta).queryAllByRole('button')).toHaveLength(0)
  })
})

describe('DocView 404 Create this page', () => {
  it('offers a lead Create this page for a valid team path', async () => {
    renderAs('lead', 'product/new-thing', {})
    fireEvent.click(await screen.findByRole('link', { name: 'Create this page' }))
    await waitFor(() =>
      expect(decodeURIComponent(screen.getByTestId('location').textContent ?? '')).toBe(
        '/docs/_new?path=product/new-thing',
      ),
    )
  })

  it('offers nothing under a repo root', async () => {
    renderAs('lead', 'tracker/x', {})
    expect(await screen.findByText('No page here')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Create this page' })).toBeNull()
  })

  it('offers nothing under the generated root (D-12)', async () => {
    renderAs('lead', 'generated/notes', {})
    expect(await screen.findByText('No page here')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Create this page' })).toBeNull()
  })

  it('offers a member nothing', async () => {
    renderAs('member', 'product/new-thing', {})
    expect(await screen.findByText('No page here')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Create this page' })).toBeNull()
  })
})

const versionOf = (over: Record<string, unknown> = {}) => ({
  page_id: 12,
  path: 'product/login-flow',
  kind: 'page',
  source: 'team',
  version: 1,
  current_version: 3,
  title: 'Login (first draft)',
  body_md: '## Draft\n\nOld text.\n',
  sections: [{ anchor: 'draft', heading: 'Draft', level: 2 }],
  status: null,
  superseded_by: null,
  spec_labels: ['spec:old'],
  visibility: 'team',
  author: { id: 1, name: 'Lena', username: 'lena' },
  created_at: '2026-11-01T10:00:00Z',
  change_note: null,
  source_ref: null,
  ...over,
})

const PAGE_GET = 'GET /docs/pages/by-path/product/login-flow'

describe('DocView history (lead)', () => {
  it('a lead sees Edit, History and More on a team page, and History opens the drawer', async () => {
    renderAs('lead', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage({ version: 3, revision: 3 })),
      'GET /docs/pages/12/versions': () =>
        json(200, {
          page_id: 12,
          path: 'product/login-flow',
          title: 'Login flow',
          current_version: 3,
          versions: [
            { version: 3, title: 'Login flow', author: { id: 1, name: 'Lena', username: 'lena' }, created_at: '2026-11-08T13:20:00Z', change_note: 'Fixed the token example', source_ref: null, status: null, visibility: 'team' },
          ],
        }),
    })
    const meta = await screen.findByTestId('doc-meta')
    const buttons = within(meta)
      .getAllByRole('button')
      .map((b) => b.getAttribute('aria-label') ?? b.textContent)
    expect(buttons).toEqual(['Edit', 'History', 'More actions for Login flow'])
    fireEvent.click(within(meta).getByRole('button', { name: 'History' }))
    expect(await screen.findByText('Fixed the token example')).toBeInTheDocument()
    expect(screen.getByText('This is the first version.')).toBeInTheDocument()
  })

  it('a lead sees History only on a repo page', async () => {
    renderAs('lead', 'tracker/architecture', {
      'GET /docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    const meta = await screen.findByTestId('doc-meta')
    expect(within(meta).getByRole('button', { name: 'History' })).toBeInTheDocument()
    expect(within(meta).queryByRole('button', { name: 'Edit' })).toBeNull()
  })

  it('a member sees no History', async () => {
    renderAs('member', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) })
    await screen.findByTestId('doc-meta')
    expect(screen.queryByRole('button', { name: 'History' })).toBeNull()
  })

  it("shows an old version with its banner, its own title, labels and body, and hides Edit", async () => {
    renderAs(
      'lead',
      'product/login-flow',
      {
        [PAGE_GET]: () => json(200, teamPage({ version: 3, revision: 3 })),
        'GET /docs/pages/12/versions/1': () => json(200, versionOf()),
      },
      1,
    )
    const banner = await screen.findByTestId('doc-version-banner')
    expect(banner).toHaveTextContent("You're viewing version 1 of 3.")
    // Among the page chrome banners, before the meta row.
    expect(within(screen.getByTestId('doc-meta')).getByTestId('doc-version-banner')).toBe(banner)
    expect(screen.getByRole('heading', { level: 1, name: 'Login (first draft)' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 2, name: /^Draft/ })).toBeInTheDocument()
    expect(screen.getByText('Old text.')).toBeInTheDocument()
    expect(screen.getByText('spec:old')).toBeInTheDocument()
    expect(screen.queryByText('Sign in.')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
    expect(screen.getByRole('button', { name: 'History' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Restore this version' })).toBeInTheDocument()
  })

  it('a missing version shows the 404 with Go to the current version', async () => {
    renderAs(
      'lead',
      'product/login-flow',
      { [PAGE_GET]: () => json(200, teamPage({ version: 3 })) },
      9,
    )
    expect(await screen.findByText('This page has no version 9.')).toBeInTheDocument()
    expect(screen.getByText('No page here')).toBeInTheDocument()
    const back = screen.getByRole('button', { name: 'Go to the current version' })
    expect(back.className).toMatch(/ant-btn-primary/)
    fireEvent.click(back)
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow'),
    )
  })

  it("ignores a member's version and shows the current page", async () => {
    renderAs('member', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) }, 1)
    expect(await screen.findByText('Sign in.')).toBeInTheDocument()
    expect(screen.queryByTestId('doc-version-banner')).toBeNull()
    expect(requests.some((r) => r.includes('/versions'))).toBe(false)
  })

  it('a stale restore warns, keeps the banner and refetches the page', async () => {
    renderAs(
      'lead',
      'product/login-flow',
      {
        [PAGE_GET]: () => json(200, teamPage({ version: 3, revision: 3 })),
        'GET /docs/pages/12/versions/1': () => json(200, versionOf()),
        'PUT /docs/pages/12': () => json(409, { detail: 'stale', code: 'stale_doc', revision: 4 }),
      },
      1,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'Restore this version' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Restore version' }))
    expect(
      await screen.findByText('Someone else saved this page. Reload to see their version.'),
    ).toBeInTheDocument()
    await waitFor(() => expect(requests.filter((r) => r === PAGE_GET)).toHaveLength(2))
    expect(screen.getByTestId('doc-version-banner')).toBeInTheDocument()
  })
})

describe('DocView archive (05-09)', () => {
  const ARCHIVED = { archived: true, archived_at: '2026-11-08T16:00:00Z' }

  it('a lead sees Edit, History and More on a team page; More holds Archive page', async () => {
    renderAs('lead', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) })
    const meta = await screen.findByTestId('doc-meta')
    const more = within(meta).getByRole('button', { name: 'More actions for Login flow' })
    expect(
      within(meta)
        .getAllByRole('button')
        .map((b) => b.getAttribute('aria-label') ?? b.textContent),
    ).toEqual(['Edit', 'History', 'More actions for Login flow'])
    fireEvent.click(more)
    expect(await screen.findByText('Archive page')).toBeInTheDocument()
  })

  it('a lead sees no More on a repo page, a member none anywhere', async () => {
    const { unmount } = renderAs('lead', 'tracker/architecture', {
      'GET /docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    await screen.findByTestId('doc-meta')
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull()
    unmount()
    renderAs('member', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) })
    await screen.findByTestId('doc-meta')
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull()
  })

  it('hides More while an old version is shown', async () => {
    renderAs(
      'lead',
      'product/login-flow',
      {
        [PAGE_GET]: () => json(200, teamPage({ version: 3 })),
        'GET /docs/pages/12/versions/1': () => json(200, versionOf()),
      },
      1,
    )
    await screen.findByTestId('doc-version-banner')
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull()
  })

  it('archiving from More shows the archived banner on the page', async () => {
    let current = teamPage()
    renderAs('lead', 'product/login-flow', {
      [PAGE_GET]: () => json(200, current),
      'POST /docs/pages/12/archive': () => {
        current = teamPage({ ...ARCHIVED, revision: 2 })
        return json(200, current)
      },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for Login flow' }))
    fireEvent.click(await screen.findByText('Archive page'))
    const ok = await screen.findByRole('button', { name: 'Archive page' })
    fireEvent.click(ok)
    expect(await screen.findByText('Archived Login flow.')).toBeInTheDocument()
    expect(await screen.findByText('This page is archived.')).toBeInTheDocument()
    expect(screen.getByText('Sign in.')).toBeInTheDocument()
  })

  it('everyone sees the archived banner (not closable); only a lead gets Unarchive page', async () => {
    const { unmount } = renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage(ARCHIVED)),
    })
    const title = await screen.findByText('This page is archived.')
    expect(
      screen.getByText("It's hidden from the tree and search, but links to it still work."),
    ).toBeInTheDocument()
    const alert = title.closest('.ant-alert') as HTMLElement
    expect(alert.className).toMatch(/ant-alert-warning/)
    expect(within(alert).queryByRole('button', { name: /close/i })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Unarchive page' })).toBeNull()
    // Among the page chrome banners.
    expect(within(screen.getByTestId('doc-meta')).getByText('This page is archived.')).toBe(title)
    unmount()
    renderAs('lead', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage(ARCHIVED)) })
    expect(await screen.findByRole('button', { name: 'Unarchive page' })).toBeInTheDocument()
  })

  it('Unarchive page brings the page back without a confirm', async () => {
    let current = teamPage(ARCHIVED)
    renderAs('lead', 'product/login-flow', {
      [PAGE_GET]: () => json(200, current),
      'POST /docs/pages/12/unarchive': () => {
        current = teamPage({ revision: 3 })
        return json(200, current)
      },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Unarchive page' }))
    expect(await screen.findByText('Login flow is back in the tree and search.')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('This page is archived.')).toBeNull())
  })

  it('an archived team page offers Unarchive only, no More with Archive page', async () => {
    renderAs('lead', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage(ARCHIVED)) })
    expect(await screen.findByRole('button', { name: 'Unarchive page' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
  })

  it('an archived repo page shows the banner with no Unarchive', async () => {
    renderAs('lead', 'tracker/architecture', {
      'GET /docs/pages/by-path/tracker/architecture': () => json(200, page(ARCHIVED)),
    })
    expect(await screen.findByText('This page is archived.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Unarchive page' })).toBeNull()
  })

  it('offers no way to delete a page', async () => {
    renderAs('lead', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) })
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for Login flow' }))
    await screen.findByText('Archive page')
    expect(screen.queryByText(/delete/i)).toBeNull()
    expect(screen.queryByRole('menuitem', { name: /delete/i })).toBeNull()
  })
})

const COMMENTS = 'GET /docs/pages/12/comments'
const COMMENT_PLACEHOLDER =
  "Write a comment… Markdown works. Comments on docs don't notify anyone."

const commentOf = (over: Record<string, unknown> = {}) => ({
  id: 5,
  page_id: 12,
  author: { id: 4, username: 'max', name: 'Max' },
  body_md: 'Is the flow current?',
  created_at: '2026-11-08T13:20:00Z',
  updated_at: '2026-11-08T13:20:00Z',
  edited: false,
  ...over,
})

describe('DocView comments (05-11)', () => {
  it('shows Comments after the body with the empty line and the form', async () => {
    renderAs('member', 'product/login-flow', { [PAGE_GET]: () => json(200, teamPage()) })
    const title = await screen.findByRole('heading', { level: 5, name: 'Comments' })
    expect(
      await screen.findByText(
        "No comments yet. Ask a question or point out something that's out of date.",
      ),
    ).toBeInTheDocument()
    // After the body in document order.
    const body = screen.getByText('Sign in.')
    expect(body.compareDocumentPosition(title) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByPlaceholderText(COMMENT_PLACEHOLDER)).toBeInTheDocument()
  })

  it('lists comments oldest first as the server sends them', async () => {
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage()),
      [COMMENTS]: () =>
        json(200, {
          items: [commentOf(), commentOf({ id: 6, body_md: 'Yes, as of today.', author: { id: 1, username: 'lena', name: 'Lena' } })],
        }),
    })
    await waitFor(() => {
      const first = screen.getByText('Is the flow current?')
      const second = screen.getByText('Yes, as of today.')
      expect(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    })
  })

  it('adds a comment, toasts and refetches the list', async () => {
    let items: unknown[] = []
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage()),
      [COMMENTS]: () => json(200, { items }),
      'POST /docs/pages/12/comments': () => {
        items = [commentOf({ body_md: 'Typo in step 2.' })]
        return json(201, items[0])
      },
    })
    const box = await screen.findByPlaceholderText(COMMENT_PLACEHOLDER)
    fireEvent.change(box, { target: { value: 'Typo in step 2.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add comment' }))
    expect(await screen.findByText('Comment added')).toBeInTheDocument()
    await waitFor(() =>
      expect(screen.getByText('Typo in step 2.', { selector: 'p' })).toBeInTheDocument(),
    )
    expect(requests.filter((r) => r === COMMENTS)).toHaveLength(2)
  })

  it('says it could not load the comments and Reload comments fetches again; the page stays', async () => {
    let fail = true
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage()),
      [COMMENTS]: () =>
        fail ? json(500, { detail: 'boom', code: 'internal_error' }) : json(200, { items: [commentOf()] }),
    })
    expect(await screen.findByText("Couldn't load the comments.")).toBeInTheDocument()
    expect(screen.getByText('Sign in.')).toBeInTheDocument()
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload comments' }))
    // waitFor, not findBy: the row re-renders once the breakpoints settle (Markdown remounts).
    await waitFor(() => expect(screen.getByText('Is the flow current?')).toBeInTheDocument())
    expect(screen.queryByText("Couldn't load the comments.")).toBeNull()
  })

  it('keeps comments open on an archived page', async () => {
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage({ archived: true, archived_at: '2026-11-08T14:00:00Z' })),
    })
    expect(await screen.findByText('This page is archived.')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 5, name: 'Comments' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add comment' })).toBeInTheDocument()
  })

  it('hides Comments while an old version is shown and never loads them', async () => {
    renderAs(
      'lead',
      'product/login-flow',
      {
        [PAGE_GET]: () => json(200, teamPage({ version: 3, revision: 3 })),
        'GET /docs/pages/12/versions/1': () => json(200, versionOf()),
      },
      1,
    )
    await screen.findByTestId('doc-version-banner')
    expect(screen.queryByRole('heading', { level: 5, name: 'Comments' })).toBeNull()
    expect(screen.queryByPlaceholderText(COMMENT_PLACEHOLDER)).toBeNull()
    expect(requests).not.toContain(COMMENTS)
  })
})

const LINKED_FROM = 'GET /docs/pages/12/linked-from'

describe('DocView Linked from tickets (05-11)', () => {
  it('lists the linking tickets after the body and before Comments, as key + title links', async () => {
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage()),
      [LINKED_FROM]: () =>
        json(200, {
          items: [
            { id: 42, key: 'UL-42', title: 'Fix the <b>login</b> redirect' },
            { id: 7, key: 'UL-7', title: 'Login page copy' },
          ],
        }),
    })
    const heading = await screen.findByRole('heading', { level: 5, name: 'Linked from tickets' })
    const section = screen.getByRole('region', { name: 'Linked from tickets' })
    const first = within(section).getByRole('link', { name: /Fix the <b>login<\/b> redirect/ })
    expect(first).toHaveAttribute('href', '/tickets/UL-42')
    expect(within(section).getByText('UL-42')).toBeInTheDocument()
    expect(within(section).getByRole('link', { name: /Login page copy/ })).toHaveAttribute(
      'href',
      '/tickets/UL-7',
    )
    // Order in the content column: body → Linked from → Comments.
    const body = screen.getByText('Sign in.')
    const comments = await screen.findByRole('heading', { level: 5, name: 'Comments' })
    expect(body.compareDocumentPosition(heading) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(heading.compareDocumentPosition(comments) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    // Rows only, no count.
    expect(within(section).queryByText(/\b2\b/)).toBeNull()
  })

  it('is absent when no ticket links the page', async () => {
    renderAs('member', 'product/login-flow', {
      [PAGE_GET]: () => json(200, teamPage()),
      [LINKED_FROM]: () => json(200, { items: [] }),
    })
    await screen.findByRole('heading', { level: 5, name: 'Comments' })
    await waitFor(() => expect(requests).toContain(LINKED_FROM))
    expect(screen.queryByRole('heading', { name: 'Linked from tickets' })).toBeNull()
  })

  it('is absent while an old version is shown and never loads', async () => {
    renderAs(
      'lead',
      'product/login-flow',
      {
        [PAGE_GET]: () => json(200, teamPage({ version: 3, revision: 3 })),
        'GET /docs/pages/12/versions/1': () => json(200, versionOf()),
        [LINKED_FROM]: () => json(200, { items: [{ id: 42, key: 'UL-42', title: 'Fix' }] }),
      },
      1,
    )
    await screen.findByTestId('doc-version-banner')
    expect(screen.queryByRole('heading', { name: 'Linked from tickets' })).toBeNull()
    expect(requests).not.toContain(LINKED_FROM)
  })
})
