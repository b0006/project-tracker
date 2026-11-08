import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocPage, DocTreeRow } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { RoutePaths, getRouteDocs } from '@/shared/const/router'
import { DocsPage } from './DocsPage'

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
  routes: Record<string, () => Response> = {},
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
    const path = new URL((input as Request).url).pathname.replace(/^\/api\/v1/, '')
    requests.push(path)
    const handler = routes[path]
    return handler ? handler() : json(404, { detail: 'Not found', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          <Routes>
            <Route path={getRouteDocs()} element={<DocsPage />} />
            <Route path={RoutePaths.docsPage} element={<DocsPage />} />
          </Routes>
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

describe('DocsPage', () => {
  it('renders /docs/tracker/architecture with the server anchors as heading ids', async () => {
    renderAt('/docs/tracker/architecture', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    const dataModel = await screen.findByRole('heading', { level: 2, name: 'Data model' })
    expect(dataModel).toHaveAttribute('id', 'data-model')
    expect(screen.getByRole('heading', { level: 2, name: 'Deviations' })).toHaveAttribute(
      'id',
      'deviations',
    )
    expect(requests).toContain('/docs/pages/by-path/tracker/architecture')
  })

  it('trims a trailing slash off the splat', async () => {
    renderAt('/docs/tracker/architecture/', {
      '/docs/pages/by-path/tracker/architecture': () => json(200, page()),
    })
    expect(await screen.findByRole('heading', { level: 2, name: 'Data model' })).toBeInTheDocument()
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
    expect(await screen.findByRole('heading', { level: 2, name: 'Data model' })).toBeInTheDocument()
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
    expect(await screen.findByRole('heading', { level: 2, name: 'Data model' })).toBeInTheDocument()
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
    expect(await screen.findByRole('heading', { level: 2, name: 'Data model' })).toBeInTheDocument()
    expect(screen.queryByTestId('docs-tree-column')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: /Pages/ }))
    const drawer = await screen.findByRole('dialog')
    expect(within(drawer).getByText('Docs')).toBeInTheDocument()
    expect(document.querySelector('.ant-drawer-open')).not.toBeNull()
    fireEvent.click(await within(drawer).findByRole('link', { name: 'Frontend pattern library' }))
    expect(await screen.findByRole('heading', { level: 2, name: 'Layers' })).toBeInTheDocument()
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
