import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocPage } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { APP_NAME } from '@/shared/const/app'
import { DocView } from './DocView'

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

/** Each call to the page endpoint takes the next response; the last one repeats. */
const renderView = (path: string, responses: (() => Response | Promise<Response>)[]) => {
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
    const next = responses[Math.min(calls, responses.length - 1)]
    calls += 1
    return next()
  })
  return render(
    <Provider store={store}>
      <MemoryRouter>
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
    expect(await screen.findByRole('heading', { level: 2, name: 'Data model' })).toBeInTheDocument()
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
    await screen.findByRole('heading', { level: 2, name: 'Data model' })
    const h1s = screen.getAllByRole('heading', { level: 1 })
    expect(h1s).toHaveLength(1)
    expect(h1s[0]).toHaveTextContent('Architecture: Project Tracker')
    expect(h1s[0]).toHaveAttribute('id', 'architecture-project-tracker')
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
    const overview = screen.getByRole('heading', { level: 2, name: 'Overview' })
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
