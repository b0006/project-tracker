import { configureStore } from '@reduxjs/toolkit'
import { useEffect } from 'react'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes, useLocation, useNavigate, type NavigateFunction } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocPage, DocSearchHit, DocTreeRow } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { RoutePaths, getRouteDocs } from '@/shared/const/router'
import { DocsPage } from './DocsPage'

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
  body_md: '# Architecture: Project Tracker\n\n## Data model\n\nTables.\n\n## Deviations\n\nNone.\n',
  sections: [
    { anchor: 'architecture-project-tracker', heading: 'Architecture: Project Tracker', level: 1 },
    { anchor: 'data-model', heading: 'Data model', level: 2 },
    { anchor: 'deviations', heading: 'Deviations', level: 2 },
  ],
  version: 3,
  revision: 3,
  author: null,
  updated_at: '2026-11-08T13:20:00Z',
  archived: false,
  archived_at: null,
  ...over,
})

const row = (path: string, title: string): DocTreeRow => ({
  path,
  title,
  kind: 'page',
  source: 'repo',
  status: null,
  visibility: 'team',
  spec_labels: [],
  position: 0,
})

const fetchMock = vi.fn()
const requests: string[] = []
/** Full request URLs (path + query), for the search parameters. */
const urls: string[] = []

const hit = (over: Partial<DocSearchHit> = {}): DocSearchHit => ({
  path: 'conventions/frontend',
  page_title: 'Frontend pattern library',
  anchor: '36-refresh-single-flight-with-three-outcomes',
  heading: '3.6 Refresh: single flight with three outcomes',
  snippet: 'One \u0002refresh\u0003 at a time, shared by every caller…',
  visibility: 'team',
  ...over,
})

/** The router location as text, so a test can read where a navigation went. */
// The router's navigate, so a test can go Back (`testNavigate(-1)`) as the browser button does.
let testNavigate: NavigateFunction = () => {}

const LocationProbe = () => {
  const location = useLocation()
  const navigate = useNavigate()
  useEffect(() => {
    testNavigate = navigate
  }, [navigate])
  return <output data-testid="location">{`${location.pathname}${location.search}${location.hash}`}</output>
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  urls.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearAccessToken()
})

/** A viewport `width` px wide: answers AntD's min-width / max-width breakpoint queries. */
const viewport = (width: number) => {
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const min = /min-width:\s*(\d+)px/.exec(query)
    const max = /max-width:\s*(\d+)px/.exec(query)
    const matches = (!min || width >= Number(min[1])) && (!max || width <= Number(max[1]))
    return {
      matches,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    } as MediaQueryList
  })
}

const renderAt = (
  url: string,
  routes: Record<string, (req: Request) => Response | Promise<Response>> = {},
  role: 'member' | 'lead' = 'member',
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
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const url = new URL((input as Request).url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    urls.push(`${path}${url.search}`)
    const req = input as Request
    // `METHOD /path` handlers win over the plain `/path` ones (writes next to reads).
    const handler = routes[`${req.method} ${path}`] ?? routes[path]
    if (handler) return handler(req)
    // A page's Comments and Linked from tickets answer empty unless a test gives them.
    if (/^\/docs\/pages\/\d+\/(comments|linked-from)$/.test(path)) return json(200, { items: [] })
    return json(404, { detail: 'Not found', code: 'not_found' })
  })
  const view = render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          <Routes>
            <Route path={getRouteDocs()} element={<DocsPage />} />
            <Route path={RoutePaths.docsPage} element={<DocsPage />} />
          </Routes>
          <LocationProbe />
        </App>
      </MemoryRouter>
    </Provider>,
  )
  return { ...view, store }
}

describe('DocsPage', () => {
  it('renders /docs/tracker/architecture with the server anchors as heading ids', async () => {
    renderAt('/docs/tracker/architecture', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    const dataModel = await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(dataModel).toHaveAttribute('id', 'data-model')
    expect(screen.getByRole('heading', { level: 2, name: /^Deviations/ })).toHaveAttribute(
      'id',
      'deviations',
    )
    expect(requests).toContain('/docs/pages/by-path/tracker/architecture')
  })

  it('trims a trailing slash off the splat', async () => {
    renderAt('/docs/tracker/architecture/', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
  })

  it('shows the grouped tree as the landing body, with no tree column', async () => {
    viewport(1280)
    renderAt('/docs', {
      '/docs/tree': () =>
        json(200, {
          pages: [
            row('tracker/architecture', 'Architecture: Project Tracker'),
            row('conventions/frontend', 'Frontend pattern library'),
          ],
        }),
    })
    expect(screen.getByRole('heading', { level: 3, name: 'Docs' })).toBeInTheDocument()
    const frontend = await screen.findByRole('link', { name: 'Frontend pattern library' })
    expect(frontend).toHaveAttribute('href', '/docs/conventions/frontend')
    expect(screen.getByRole('navigation', { name: 'Docs pages' })).toBeInTheDocument()
    expect(screen.getByText('Team conventions')).toBeInTheDocument()
    expect(screen.getByText('Tracker architecture')).toBeInTheDocument()
    expect(screen.queryByTestId('docs-tree-column')).toBeNull()
    expect(screen.queryByRole('button', { name: /Pages/ })).toBeNull()
  })

  it.each([
    ['member', 'No product architecture pages yet. Your lead adds them as the product spec takes shape.'],
    ['lead', 'No product architecture pages yet.'],
  ] as const)('tells a %s there are no product pages yet', async (role, line) => {
    renderAt(
      '/docs',
      {
        '/docs/tree': () =>
          json(200, { pages: [row('conventions/frontend', 'Frontend pattern library')] }),
      },
      role,
    )
    expect(await screen.findByText(line)).toBeInTheDocument()
  })

  it('shows No docs yet on the landing when there are no pages, and no product line', async () => {
    renderAt('/docs', { '/docs/tree': () => json(200, { pages: [] }) })
    expect(await screen.findByText('No docs yet')).toBeInTheDocument()
    expect(
      screen.getByText('The repo docs show up here after the next release syncs them.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/No product architecture pages yet/)).toBeNull()
  })

  it('keeps loading the page when the tree fails', async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
      '/docs/tree': () => json(500, { detail: 'boom', code: 'internal_error' }),
    })
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
    expect(await screen.findByText("Couldn't load the docs.")).toBeInTheDocument()
  })

  it('shows no product line once a product page exists', async () => {
    renderAt('/docs', {
      '/docs/tree': () =>
        json(200, { pages: [row('product/architecture', 'Product overview')] }),
    })
    await screen.findByRole('link', { name: 'Product overview' })
    expect(screen.queryByText(/No product architecture pages yet/)).toBeNull()
  })

  it('shows a page next to the 240px tree column from md', async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
      '/docs/tree': () =>
        json(200, { pages: [row('tracker/architecture', 'Architecture: Project Tracker')] }),
    })
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
    const column = screen.getByTestId('docs-tree-column')
    expect(column).toHaveStyle({ width: '240px', position: 'sticky', top: '88px' })
    expect(column.style.maxHeight).toBe('calc(100vh - 112px)')
    expect(
      await within(column).findByRole('link', { name: 'Architecture: Project Tracker' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Pages/ })).toBeNull()
  })

  it('below md opens the tree in the Pages drawer, which closes on a page click', async () => {
    viewport(375)
    renderAt('/docs/tracker/architecture', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
      '/docs/pages/by-path/conventions/frontend': () =>
        json(200, page({ path: 'conventions/frontend', title: 'Frontend', body_md: '# Frontend\n\n## Layers\n' })),
      '/docs/tree': () =>
        json(200, {
          pages: [
            row('tracker/architecture', 'Architecture: Project Tracker'),
            row('conventions/frontend', 'Frontend pattern library'),
          ],
        }),
    })
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
    expect(screen.queryByTestId('docs-tree-column')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Pages/ }))
    const drawer = await screen.findByRole('dialog')
    expect(within(drawer).getByText('Docs')).toBeInTheDocument()
    expect(document.querySelector('.ant-drawer-open')).not.toBeNull()
    fireEvent.click(await within(drawer).findByRole('link', { name: 'Frontend pattern library' }))
    expect(await screen.findByRole('heading', { level: 2, name: /^Layers/ })).toBeInTheDocument()
    await waitFor(() =>
      expect(document.querySelector('.ant-drawer-open')).toBeNull(),
    )
  })

  it.each(['/docs/Bad_Path', '/docs/a/b/c/d/e', '/docs/a/../b'])(
    'shows No page here for %s and sends no request',
    async (url) => {
      renderAt(url)
      expect(await screen.findByText('No page here')).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Go to Docs' })).toHaveAttribute('href', '/docs')
      expect(requests.filter((r) => r.startsWith('/docs/pages'))).toEqual([])
    },
  )

  it('titles the landing Docs · {APP_NAME}', async () => {
    renderAt('/docs', { '/docs/tree': () => json(200, { pages: [] }) })
    await waitFor(() => expect(document.title).toBe(`Docs · ${APP_NAME}`))
  })

  it('Go to Docs opens the landing in the app', async () => {
    renderAt('/docs/Bad_Path', { '/docs/tree': () => json(200, { pages: [] }) })
    fireEvent.click(await screen.findByRole('link', { name: 'Go to Docs' }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Docs' })).toBeInTheDocument()
    expect(screen.queryByText('No page here')).toBeNull()
  })
})

const searchRequests = () => urls.filter((u) => u.startsWith('/docs/search'))
const field = () => screen.getByLabelText('Search docs')
const search = (text: string) => {
  fireEvent.change(field(), { target: { value: text } })
  fireEvent.keyDown(field(), { key: 'Enter', code: 'Enter', keyCode: 13 })
  // rc-input locks Enter until its keyup (one search per key press).
  fireEvent.keyUp(field(), { key: 'Enter', code: 'Enter', keyCode: 13 })
}
const location = () => screen.getByTestId('location').textContent

describe('DocsPage search', () => {
  const pageRoutes = {
    '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    '/docs/tree': () => json(200, { pages: [] }),
  }

  it('has a search landmark with a labelled field on the landing and on a page', async () => {
    renderAt('/docs', { '/docs/tree': () => json(200, { pages: [] }) })
    expect(screen.getByRole('search')).toBeInTheDocument()
    expect(within(screen.getByRole('search')).getByLabelText('Search docs')).toHaveAttribute(
      'placeholder',
      'Search docs',
    )
  })

  it('Enter navigates to /docs?q=refresh and lists highlighted section hits with deep links', async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture', {
      ...pageRoutes,
      '/docs/search': () =>
        json(200, {
          q: 'refresh',
          hits: [
            hit(),
            hit({
              path: 'guides/mcp-setup',
              page_title: 'Подключение MCP',
              anchor: '1-получите-личный-токен',
              heading: '1. Получите личный токен',
              snippet: 'Токен для \u0002refresh\u0003',
            }),
            hit({
              path: 'lead/memo',
              page_title: 'Lead memo',
              anchor: '',
              heading: '',
              snippet: 'Top of the page \u0002refresh\u0003',
              visibility: 'lead',
            }),
          ],
        }),
    })
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    search('refresh')
    expect(location()).toBe('/docs?q=refresh')
    expect(await screen.findByRole('heading', { level: 5, name: 'Results for “refresh”' })).toBeInTheDocument()
    expect(await screen.findByText('3 sections')).toHaveAttribute('aria-live', 'polite')
    expect(searchRequests()).toEqual(['/docs/search?q=refresh&limit=20'])

    const rows = screen.getAllByTestId('doc-search-hit')
    expect(rows).toHaveLength(3)
    expect(within(rows[0]).getByRole('link', { name: '3.6 Refresh: single flight with three outcomes' })).toHaveAttribute(
      'href',
      '/docs/conventions/frontend#36-refresh-single-flight-with-three-outcomes',
    )
    expect(within(rows[0]).getByText('/docs/conventions/frontend')).toBeInTheDocument()
    expect(rows[0]).toHaveTextContent('Frontend pattern library · /docs/conventions/frontend')
    const marks = rows[0].querySelectorAll('mark')
    expect([...marks].map((m) => m.textContent)).toEqual(['refresh'])
    expect(rows[0]).toHaveTextContent('One refresh at a time, shared by every caller…')
    expect(rows[0].textContent).not.toContain('\u0002')
    expect(rows[0].textContent).not.toContain('\u0003')
    // A Cyrillic anchor is percent-encoded in the link (it survives any paste target).
    expect(within(rows[1]).getByRole('link', { name: '1. Получите личный токен' })).toHaveAttribute(
      'href',
      `/docs/guides/mcp-setup#${encodeURIComponent('1-получите-личный-токен')}`,
    )
    // A top-of-page hit reads as the page title and links to the page; a lead page is tagged.
    expect(within(rows[2]).getByRole('link', { name: 'Lead memo' })).toHaveAttribute('href', '/docs/lead/memo')
    expect(within(rows[2]).getByText('Lead only')).toBeInTheDocument()
    expect(within(rows[0]).queryByText('Lead only')).toBeNull()
    // No outline column and no tree column on the results.
    expect(screen.queryByTestId('docs-tree-column')).toBeNull()
    expect(screen.getByLabelText('Search docs')).toHaveValue('refresh')
  })

  it('opens a result in the app', async () => {
    renderAt('/docs?q=refresh', {
      ...pageRoutes,
      '/docs/search': () =>
        json(200, { q: 'refresh', hits: [hit({ path: 'tracker/architecture', anchor: 'data-model', heading: 'Data model' })] }),
    })
    fireEvent.click(await screen.findByRole('link', { name: 'Data model' }))
    expect(location()).toBe('/docs/tracker/architecture#data-model')
    expect(await screen.findByRole('heading', { level: 2, name: /^Data model/ })).toBeInTheDocument()
  })

  it('renders markup in titles and snippets as text, never as HTML', async () => {
    renderAt('/docs?q=img', {
      '/docs/search': () =>
        json(200, {
          q: 'img',
          hits: [
            hit({
              heading: '<img src=x onerror="alert(1)">',
              page_title: '<b>bold</b>',
              snippet: '<img src=x onerror="alert(2)"> \u0002<script>alert(3)</script>\u0003',
            }),
          ],
        }),
    })
    const row = await screen.findByTestId('doc-search-hit')
    expect(row.querySelector('img, script, b')).toBeNull()
    expect(row).toHaveTextContent('<img src=x onerror="alert(1)">')
    expect(row.querySelector('mark')?.textContent).toBe('<script>alert(3)</script>')
  })

  it('sends nothing for one character and says to type at least 2', async () => {
    renderAt('/docs/tracker/architecture', pageRoutes)
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    search(' a ')
    expect(await screen.findByText('Type at least 2 characters.')).toBeInTheDocument()
    expect(location()).toBe('/docs/tracker/architecture')
    expect(searchRequests()).toEqual([])
    fireEvent.change(field(), { target: { value: 'ab' } })
    expect(screen.queryByText('Type at least 2 characters.')).toBeNull()
  })

  it('a /docs?q= link with one character sends nothing', async () => {
    renderAt('/docs?q=a', {})
    expect(await screen.findByText('Type at least 2 characters.')).toBeInTheDocument()
    expect(searchRequests()).toEqual([])
  })

  it('says no sections match, and points to Quick open for tickets', async () => {
    renderAt('/docs?q=xyz', { '/docs/search': () => json(200, { q: 'xyz', hits: [] }) })
    expect(await screen.findByRole('heading', { level: 5, name: 'No sections match “xyz”' })).toBeInTheDocument()
    expect(
      screen.getByText(
        'Try fewer or different words. Docs search looks at headings and text. To find a ticket, use Quick open (Ctrl+K or ⌘K).',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('doc-search-hit')).toBeNull()
  })

  it('shows a 3-row skeleton while searching', () => {
    const { container } = renderAt('/docs?q=refresh', {
      '/docs/search': () => new Promise<Response>(() => {}) as unknown as Response,
    })
    const results = screen.getByTestId('doc-search-results')
    const skeleton = results.querySelector('.ant-skeleton.ant-skeleton-active')
    expect(skeleton).not.toBeNull()
    expect(container.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(3)
  })

  it("says it couldn't search, and Search again asks again", async () => {
    let calls = 0
    renderAt('/docs?q=refresh', {
      '/docs/search': () => {
        calls += 1
        return calls === 1
          ? json(500, { detail: 'boom', code: 'internal_error' })
          : json(200, { q: 'refresh', hits: [hit()] })
      },
    })
    expect(await screen.findByText("Couldn't search the docs.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Search again' }))
    expect(await screen.findByTestId('doc-search-hit')).toBeInTheDocument()
    expect(searchRequests()).toHaveLength(2)
  })

  it('says the first 20 are shown when the limit is reached', async () => {
    renderAt('/docs?q=the', {
      '/docs/search': () =>
        json(200, {
          q: 'the',
          hits: Array.from({ length: 20 }, (_, i) => hit({ anchor: `s-${i}`, heading: `Section ${i}` })),
        }),
    })
    expect(await screen.findByText('20 sections')).toBeInTheDocument()
    expect(screen.getByText('Showing the first 20 sections. Add a word to narrow it down.')).toBeInTheDocument()
  })

  it('Esc returns to the page the search started from, even after a refined search', async () => {
    renderAt('/docs/tracker/architecture', {
      ...pageRoutes,
      '/docs/search': () => json(200, { q: 'x', hits: [] }),
    })
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    search('refresh')
    expect(location()).toBe('/docs?q=refresh')
    search('refresh token')
    expect(location()).toBe('/docs?q=refresh%20token')
    fireEvent.keyDown(field(), { key: 'Escape', code: 'Escape', keyCode: 27 })
    expect(location()).toBe('/docs/tracker/architecture')
    // The page comes back from the cache and refetches; allow a slow CI box some time.
    await screen.findByText('Data model', { selector: 'h2' }, { timeout: 3000 })
    expect(field()).toHaveValue('')
  })

  it('clearing the field returns to the landing when the search started there', async () => {
    renderAt('/docs', {
      '/docs/tree': () => json(200, { pages: [] }),
      '/docs/search': () => json(200, { q: 'x', hits: [] }),
    })
    search('refresh')
    expect(location()).toBe('/docs?q=refresh')
    const clear = document.querySelector('.ant-input-clear-icon') as HTMLElement
    fireEvent.click(clear)
    expect(location()).toBe('/docs')
    expect(await screen.findByRole('heading', { level: 3, name: 'Docs' })).toBeInTheDocument()
  })
})

const outlinePage = (over: Partial<DocPage> = {}) =>
  page({
    body_md:
      '# Architecture: Project Tracker\n\n## Data model\n\nTables.\n\n### Tickets\n\nRows.\n\n#### Keys\n\nUL.\n\n## Деплой\n\nBox.\n',
    sections: [
      { anchor: 'architecture-project-tracker', heading: 'Architecture: Project Tracker', level: 1 },
      { anchor: 'data-model', heading: 'Data model', level: 2 },
      { anchor: 'tickets', heading: 'Tickets', level: 3 },
      { anchor: 'keys', heading: 'Keys', level: 4 },
      { anchor: 'деплой', heading: 'Деплой', level: 2 },
    ],
    ...over,
  })

const flatPage = () =>
  page({
    body_md: '# Architecture: Project Tracker\n\nJust text.\n',
    sections: [
      { anchor: 'architecture-project-tracker', heading: 'Architecture: Project Tracker', level: 1 },
    ],
  })

const outlineRoutes = (body: () => DocPage = () => outlinePage()) => ({
  '/docs/pages/by-path/tracker/architecture': () => json(200, body()),
  '/docs/tree': () => json(200, { pages: [row('tracker/architecture', 'Architecture: Project Tracker'), row('conventions/frontend', 'Frontend pattern library')] }),
  '/docs/pages/by-path/conventions/frontend': () =>
    json(200, page({ path: 'conventions/frontend', title: 'Frontend', body_md: '# Frontend\n\n## Layers\n', sections: [] })),
})

describe('DocsPage outline', () => {
  beforeEach(() => {
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  })

  it('from xl shows the h2/h3 outline in a 200px sticky right column, h3 nested, no button', async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture', outlineRoutes())
    const nav = await screen.findByRole('navigation', { name: 'On this page' })
    const column = screen.getByTestId('docs-outline-column')
    expect(column).toContainElement(nav)
    expect(column).toHaveStyle({ width: '200px', position: 'sticky', top: '88px' })
    expect(column.style.maxHeight).toBe('calc(100vh - 112px)')
    expect(within(nav).getByText('On this page')).toBeInTheDocument()
    const links = within(nav).getAllByRole('link')
    expect(links.map((a) => a.textContent)).toEqual(['Data model', 'Tickets', 'Деплой'])
    // Unencoded hrefs: AntD Anchor looks the raw text up with getElementById.
    expect(links.map((a) => a.getAttribute('href'))).toEqual(['#data-model', '#tickets', '#деплой'])
    expect(links[0]).toHaveAttribute('title', 'Data model')
    // h3 nested under its h2.
    const dataModelItem = links[0].closest('.ant-anchor-link') as HTMLElement
    expect(within(dataModelItem).getByRole('link', { name: 'Tickets' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /On this page/ })).toBeNull()
  })

  it('an outline click jumps to the heading at once, without a history entry', async () => {
    viewport(1280)
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    renderAt('/docs/tracker/architecture', outlineRoutes())
    const nav = await screen.findByRole('navigation', { name: 'On this page' })
    fireEvent.click(within(nav).getByRole('link', { name: 'Деплой' }))
    const heading = screen.getByRole('heading', { level: 2, name: /^Деплой/ })
    expect(scroll.mock.contexts.at(-1)).toBe(heading)
    expect(document.activeElement).toBe(heading)
    expect(window.location.hash).toBe(`#${encodeURIComponent('деплой')}`)
    window.history.replaceState(null, '', '/')
  })

  it('between md and xl opens the outline in a drawer that closes on a click', async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', outlineRoutes())
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(screen.queryByTestId('docs-outline-column')).toBeNull()
    fireEvent.click(await screen.findByRole('button', { name: /On this page/ }))
    const drawer = await screen.findByRole('dialog')
    expect(within(drawer).getByRole('navigation', { name: 'On this page' })).toBeInTheDocument()
    fireEvent.click(within(drawer).getByRole('link', { name: 'Tickets' }))
    await waitFor(() => expect(document.querySelector('.ant-drawer-open')).toBeNull())
  })

  it('below md shows Pages and On this page together under the search', async () => {
    viewport(375)
    renderAt('/docs/tracker/architecture', outlineRoutes())
    const button = await screen.findByRole('button', { name: /On this page/ })
    const pages = screen.getByRole('button', { name: /Pages/ })
    expect(button.parentElement).toBe(pages.parentElement)
  })

  it.each([1280, 1024])('a page with no h2/h3 has no outline and no button at %ipx', async (width) => {
    viewport(width)
    renderAt('/docs/tracker/architecture', outlineRoutes(flatPage))
    await screen.findByText('Just text.')
    expect(screen.queryByRole('navigation', { name: 'On this page' })).toBeNull()
    expect(screen.queryByTestId('docs-outline-column')).toBeNull()
    expect(screen.queryByRole('button', { name: /On this page/ })).toBeNull()
  })

  it('the landing and the search results have no outline', async () => {
    viewport(1280)
    renderAt('/docs', { ...outlineRoutes(), '/docs/search': () => json(200, { q: 'x', hits: [] }) })
    await screen.findByRole('heading', { level: 3, name: 'Docs' })
    expect(screen.queryByRole('navigation', { name: 'On this page' })).toBeNull()
    search('tickets')
    await screen.findByText(/No sections match/)
    expect(screen.queryByRole('navigation', { name: 'On this page' })).toBeNull()
    expect(screen.queryByRole('button', { name: /On this page/ })).toBeNull()
  })

  it('moves focus to the page title after opening another page from the tree', async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture', outlineRoutes())
    const column = await screen.findByTestId('docs-tree-column')
    fireEvent.click(await within(column).findByRole('link', { name: 'Frontend pattern library' }))
    const title = await screen.findByRole('heading', { level: 1, name: /^Frontend/ })
    await waitFor(() => expect(document.activeElement).toBe(title))
  })
})

const leadRoutes = (over: Record<string, (req: Request) => Response | Promise<Response>> = {}) => ({
  '/docs/tree': () =>
    json(200, { pages: [row('tracker/architecture', 'Architecture: Project Tracker')] }),
  '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
  '/specs/progress': () => json(200, { items: [] }),
  ...over,
})

describe('DocsPage new page (lead)', () => {
  it("a lead's New page tops the tree column and opens /docs/_new?path=product/", async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', leadRoutes(), 'lead')
    const column = await screen.findByTestId('docs-tree-column')
    fireEvent.click(await within(column).findByRole('button', { name: 'New page' }))
    await waitFor(() =>
      expect(decodeURIComponent(screen.getByTestId('location').textContent ?? '')).toBe(
        '/docs/_new?path=product/',
      ),
    )
    expect(await screen.findByRole('heading', { level: 3, name: 'New page' })).toBeInTheDocument()
    expect(document.title).toBe(`New page · Docs · ${APP_NAME}`)
  })

  it('a member sees no New page in the tree column', async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', leadRoutes(), 'member')
    const column = await screen.findByTestId('docs-tree-column')
    await within(column).findByRole('link', { name: 'Architecture: Project Tracker' })
    expect(within(column).queryByRole('button', { name: 'New page' })).toBeNull()
  })

  it('New page tops the Pages drawer below md', async () => {
    viewport(375)
    renderAt('/docs/tracker/architecture', leadRoutes(), 'lead')
    fireEvent.click(await screen.findByRole('button', { name: /Pages/ }))
    const drawer = await screen.findByRole('dialog')
    expect(await within(drawer).findByRole('button', { name: 'New page' })).toBeInTheDocument()
  })

  it('creating a page navigates to it', async () => {
    viewport(1024)
    const created = page({
      id: 21,
      path: 'product/login-flow',
      title: 'Login flow',
      source: 'team',
      body_md: '## Steps\n\nSign in.\n',
      sections: [{ anchor: 'steps', heading: 'Steps', level: 2 }],
      version: 1,
      revision: 1,
      author: { id: 4, name: 'Max', username: 'max' },
    })
    let posted: unknown = null
    renderAt(
      '/docs/_new?path=product/',
      leadRoutes({
        'POST /docs/pages': async (req) => {
          posted = await req.json()
          return json(201, created)
        },
        '/docs/pages/by-path/product/login-flow': () => json(200, created),
      }),
      'lead',
    )
    fireEvent.change(await screen.findByLabelText('Title'), { target: { value: 'Login flow' } })
    fireEvent.change(screen.getByPlaceholderText('Write in markdown…'), {
      target: { value: '## Steps\n\nSign in.\n' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Create page' }))
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow'),
    )
    expect(posted).toMatchObject({ path: 'product/login-flow', title: 'Login flow' })
    expect(await screen.findByRole('heading', { level: 2, name: /^Steps/ })).toBeInTheDocument()
    expect(await screen.findByText('Created Login flow.')).toBeInTheDocument()
  })

  it('the landing tells a lead there are no product pages and offers New page', async () => {
    renderAt(
      '/docs',
      { '/docs/tree': () => json(200, { pages: [row('conventions/frontend', 'Frontend')] }) },
      'lead',
    )
    fireEvent.click(await screen.findByRole('button', { name: 'New page' }))
    await waitFor(() =>
      expect(decodeURIComponent(screen.getByTestId('location').textContent ?? '')).toBe(
        '/docs/_new?path=product/',
      ),
    )
  })
})

describe('DocsPage /docs/_new', () => {
  it('a member sees the 403 with Go to Docs', async () => {
    renderAt('/docs/_new?path=product/', leadRoutes(), 'member')
    expect(await screen.findByText('Leads only')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Only a team lead can create doc pages. You can read and comment on every page.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Title')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Go to Docs' }))
    expect(await screen.findByRole('heading', { level: 3, name: 'Docs' })).toBeInTheDocument()
  })

  it('prefills spec:login and the product/ prefix from the link', async () => {
    renderAt('/docs/_new?spec=spec:login&path=product/', leadRoutes(), 'lead')
    expect(await screen.findByText('spec:login')).toBeInTheDocument()
    expect((screen.getByLabelText('Path') as HTMLInputElement).value).toBe('product/')
  })

  it('ignores an invalid spec value', async () => {
    renderAt('/docs/_new?spec=bad&path=product/', leadRoutes(), 'lead')
    await screen.findByLabelText('Title')
    expect(screen.queryByText('bad')).toBeNull()
    expect(screen.queryByText('spec:bad')).toBeNull()
  })

  it('a lead on an empty landing gets New page in No docs yet', async () => {
    renderAt('/docs', { '/docs/tree': () => json(200, { pages: [] }) }, 'lead')
    expect(await screen.findByText('No docs yet')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'New page' }))
    await waitFor(() =>
      expect(decodeURIComponent(screen.getByTestId('location').textContent ?? '')).toBe(
        '/docs/_new?path=product/',
      ),
    )
  })

  it('Discard draft goes back to the page the lead came from', async () => {
    viewport(1024)
    renderAt('/docs/tracker/architecture', leadRoutes(), 'lead')
    const column = await screen.findByTestId('docs-tree-column')
    fireEvent.click(await within(column).findByRole('button', { name: 'New page' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Discard draft' }))
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/tracker/architecture'),
    )
  })

  it('Discard draft opens the landing when the editor was the first page', async () => {
    renderAt('/docs/_new', leadRoutes(), 'lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Discard draft' }))
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/docs'))
  })
})

describe('DocsPage ?version= (05-09)', () => {
  const versionRoutes = () => ({
    '/docs/tree': () => json(200, { pages: [] }),
    '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    '/docs/pages/7/versions/2': () =>
      json(200, {
        page_id: 7,
        path: 'tracker/architecture',
        kind: 'page',
        source: 'repo',
        version: 2,
        current_version: 3,
        title: 'Architecture (older)',
        body_md: '## Old model\n\nOld.\n\n## Old deploy\n\nOld too.\n',
        sections: [
          { anchor: 'old-model', heading: 'Old model', level: 2 },
          { anchor: 'old-deploy', heading: 'Old deploy', level: 2 },
        ],
        status: null,
        superseded_by: null,
        spec_labels: [],
        visibility: 'team',
        author: null,
        created_at: '2026-11-01T10:00:00Z',
        change_note: null,
        source_ref: 'a1b2c3d',
      }),
  })

  it("ignores a member's ?version= and shows the current page", async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture?version=2', versionRoutes(), 'member')
    expect(await screen.findByText('Tables.')).toBeInTheDocument()
    expect(screen.queryByTestId('doc-version-banner')).toBeNull()
    expect(requests.some((r) => r.includes('/versions'))).toBe(false)
  })

  it("a lead's ?version= shows that version, and the outline follows its headings", async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture?version=2', versionRoutes(), 'lead')
    expect(await screen.findByTestId('doc-version-banner')).toHaveTextContent(
      "You're viewing version 2 of 3.",
    )
    expect(screen.getByText('Old too.')).toBeInTheDocument()
    const nav = await screen.findByRole('navigation', { name: 'On this page' })
    await waitFor(() =>
      expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual([
        'Old model',
        'Old deploy',
      ]),
    )
    // One version request: DocsPage and DocView share the cached query.
    expect(requests.filter((r) => r === '/docs/pages/7/versions/2')).toHaveLength(1)
  })

  it('ignores a version that is not a positive number', async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture?version=abc', versionRoutes(), 'lead')
    expect(await screen.findByText('Tables.')).toBeInTheDocument()
    expect(screen.queryByTestId('doc-version-banner')).toBeNull()
  })
})

const COMMENT_PLACEHOLDER = "Write a comment… Markdown works. Comments on docs don't notify anyone."

const twoPageRoutes = () => ({
  ...outlineRoutes(),
  '/docs/pages/by-path/conventions/frontend': () =>
    json(
      200,
      page({
        id: 8,
        path: 'conventions/frontend',
        title: 'Frontend pattern library',
        body_md: '# Frontend\n\nText.\n',
        sections: [{ anchor: 'frontend', heading: 'Frontend', level: 1 }],
      }),
    ),
})

describe('DocsPage per-page state (WR-01)', () => {
  beforeEach(() => {
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  })

  it('a comment draft typed on one page never shows under another, cached page', async () => {
    viewport(1280)
    renderAt('/docs/tracker/architecture', twoPageRoutes())
    const column = await screen.findByTestId('docs-tree-column')
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    fireEvent.click(await within(column).findByRole('link', { name: 'Frontend pattern library' }))
    await screen.findByRole('heading', { level: 1, name: /^Frontend/ })
    fireEvent.change(await screen.findByPlaceholderText(COMMENT_PLACEHOLDER), {
      target: { value: 'Draft for the frontend page' },
    })
    // Back to the first page, which is still in the cache: same render, no skeleton.
    fireEvent.click(within(column).getByRole('link', { name: 'Architecture: Project Tracker' }))
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(screen.getByPlaceholderText(COMMENT_PLACEHOLDER)).toHaveValue('')
    expect(screen.queryByDisplayValue('Draft for the frontend page')).toBeNull()
  })
})

describe('DocsPage scroll and focus on navigation only (WR-02, WR-03)', () => {
  it('opening another page from the tree scrolls the window to the top', async () => {
    viewport(1280)
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt('/docs/tracker/architecture', twoPageRoutes())
    const column = await screen.findByTestId('docs-tree-column')
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    scrollTo.mockClear()
    fireEvent.click(await within(column).findByRole('link', { name: 'Frontend pattern library' }))
    await screen.findByRole('heading', { level: 1, name: /^Frontend/ })
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 0 }))
  })

  it('going Back to a page keeps the reader where they were: no scroll to the top (R2 WR-02)', async () => {
    viewport(1280)
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt('/docs/tracker/architecture', twoPageRoutes())
    const column = await screen.findByTestId('docs-tree-column')
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    fireEvent.click(await within(column).findByRole('link', { name: 'Frontend pattern library' }))
    await screen.findByRole('heading', { level: 1, name: /^Frontend/ })
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 0 }))
    scrollTo.mockClear()
    act(() => {
      void testNavigate(-1)
    })
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(screen.getByTestId('location')).toHaveTextContent('/docs/tracker/architecture')
    await new Promise((r) => setTimeout(r, 50))
    expect(scrollTo).not.toHaveBeenCalled()
  })

  it("a refetch with a teammate's new version neither re-jumps to the hash nor moves focus", async () => {
    viewport(1280)
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    let version = 3
    const { store } = renderAt('/docs/tracker/architecture#data-model', {
      ...outlineRoutes(() => outlinePage({ version, revision: version })),
    })
    const heading = await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    await waitFor(() => expect(document.activeElement).toBe(heading))
    const jumps = scroll.mock.calls.length
    // The reader moves on (focus elsewhere), then the page refetches with version 4.
    const other = screen.getByRole('heading', { level: 2, name: /^Деплой/ })
    other.focus()
    version = 4
    store.dispatch(rtkApi.util.invalidateTags([{ type: 'Doc', id: 'tracker/architecture' }]))
    await waitFor(() =>
      expect(requests.filter((r) => r === '/docs/pages/by-path/tracker/architecture').length).toBeGreaterThan(1),
    )
    await new Promise((r) => setTimeout(r, 50))
    expect(scroll.mock.calls.length).toBe(jumps)
    expect(document.activeElement).toBe(other)
  })
})

describe('DocsPage missing-section notice follows the address bar (WR-07)', () => {
  const NOTICE = /That section isn't on this page anymore/

  it('clears when an outline click replaces a stale hash with a real section', async () => {
    viewport(1280)
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt('/docs/tracker/architecture#renamed-section', outlineRoutes())
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
    const nav = await screen.findByRole('navigation', { name: 'On this page' })
    fireEvent.click(within(nav).getByRole('link', { name: 'Деплой' }))
    await waitFor(() => expect(screen.queryByText(NOTICE)).toBeNull())
    window.history.replaceState(null, '', '/')
  })

  it('shows when a hashchange brings in a hash the page does not have', async () => {
    viewport(1280)
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt('/docs/tracker/architecture', outlineRoutes())
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(screen.queryByText(NOTICE)).toBeNull()
    window.history.replaceState(null, '', '#gone')
    fireEvent(window, new Event('hashchange'))
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
    window.history.replaceState(null, '', '/')
  })
})

describe('DocsPage drawers close on navigation (IN-09)', () => {
  it('an outline drawer left open does not reopen on the next page with an outline', async () => {
    viewport(1024)
    vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderAt('/docs/tracker/architecture', twoPageRoutes())
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    fireEvent.click(await screen.findByRole('button', { name: /On this page/ }))
    await screen.findByRole('dialog')
    const column = screen.getByTestId('docs-tree-column')
    // To a page with no outline (the drawer unmounts), then back to one with an outline.
    fireEvent.click(await within(column).findByRole('link', { name: 'Frontend pattern library' }))
    await screen.findByRole('heading', { level: 1, name: /^Frontend/ })
    fireEvent.click(within(column).getByRole('link', { name: 'Architecture: Project Tracker' }))
    await screen.findByRole('heading', { level: 2, name: /^Data model/ })
    expect(await screen.findByRole('button', { name: /On this page/ })).toBeInTheDocument()
    expect(document.querySelector('.ant-drawer-open')).toBeNull()
  })
})
