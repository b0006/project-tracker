import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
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
  vi.unstubAllGlobals()
  clearAccessToken()
})

const renderAt = (url: string, routes: Record<string, () => Response> = {}) => {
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

  it('lists every tree page on /docs as a link, ordered by path', async () => {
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
    const links = screen.getAllByRole('link').map((a) => a.getAttribute('href'))
    expect(links).toEqual(['/docs/conventions/frontend', '/docs/tracker/architecture'])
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
