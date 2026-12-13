import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocTreeRow } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DocsTree } from './DocsTree'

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

const row = (path: string, title: string, over: Partial<DocTreeRow> = {}): DocTreeRow => ({
  path,
  title,
  kind: 'page',
  source: 'repo',
  status: null,
  visibility: 'team',
  spec_labels: [],
  position: 0,
  ...over,
})

const adr = (path: string, title: string, status = 'accepted') =>
  row(path, title, { kind: 'adr', status, position: Number(path.split('/').pop()!.slice(0, 4)) })

const ROWS: DocTreeRow[] = [
  row('conventions/frontend', 'Frontend pattern library', { position: 0 }),
  row('conventions/backend-and-infra', 'Backend and infra', { position: 1 }),
  row('tracker/architecture', 'Architecture: Project Tracker', { position: 2 }),
  adr('tracker/adr/0006-mcp-budget', 'MCP tool budget', 'superseded'),
  adr('tracker/adr/0016-worker', 'Worker container'),
  adr('tracker/adr/0019-budget-raised', 'MCP tool budget raised', 'proposed'),
  row('guides/mcp-setup', 'MCP setup', { position: 3 }),
  row('product/architecture', 'Product overview', { source: 'team' }),
  row('project/process', 'Process', { source: 'team' }),
]

const fetchMock = vi.fn()

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const renderTree = (
  props: Partial<Parameters<typeof DocsTree>[0]> = {},
  tree: () => Response | Promise<Response> = () => json(200, { pages: ROWS }),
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
  fetchMock.mockImplementation(async () => tree())
  return render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <DocsTree variant="column" {...props} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const nodeTitles = () =>
  [...document.querySelectorAll('.ant-tree-treenode .ant-tree-title')].map((n) =>
    n.textContent?.trim(),
  )

describe('DocsTree', () => {
  it('is the Docs pages landmark and shows the groups and labels in order', async () => {
    renderTree()
    const nav = await screen.findByRole('navigation', { name: 'Docs pages' })
    expect(nav).toBeInTheDocument()
    await screen.findByText('Frontend pattern library')
    expect(nodeTitles()).toEqual([
      'Project',
      'Process',
      'Product architecture',
      'Product overview',
      'Guides',
      'MCP setup',
      'Deprecated',
      'Team conventions',
      'Frontend pattern library',
      'Backend and infra',
      'Tracker architecture',
      'Architecture: Project Tracker',
      'ADRs',
    ])
  })

  it('links a page to /docs/<path> and leaves folders without a link', async () => {
    renderTree()
    const link = await screen.findByRole('link', { name: 'Frontend pattern library' })
    expect(link).toHaveAttribute('href', '/docs/conventions/frontend')
    expect(screen.queryByRole('link', { name: 'Team conventions' })).toBeNull()
    expect(screen.getByText('Frontend pattern library')).toHaveAttribute(
      'title',
      'Frontend pattern library',
    )
  })

  it('shows ADR numbers and expands the ADR folder holding the current page', async () => {
    renderTree({ currentPath: 'tracker/adr/0016-worker' })
    const link = await screen.findByRole('link', { name: /Worker container/ })
    expect(link).toHaveAttribute('href', '/docs/tracker/adr/0016-worker')
    expect(link).toHaveTextContent('0016Worker container')
    expect(screen.getByText('0016').tagName).toBe('SPAN')
    expect(screen.getByRole('link', { name: /MCP tool budget raised/ })).toBeInTheDocument()
  })

  it('selects the current page', async () => {
    renderTree({ currentPath: 'tracker/adr/0016-worker' })
    const link = await screen.findByRole('link', { name: /Worker container/ })
    expect(link.closest('.ant-tree-node-content-wrapper')).toHaveClass(
      'ant-tree-node-selected',
    )
  })

  it('keeps the ADR folder collapsed when the current page is elsewhere', async () => {
    renderTree({ currentPath: 'tracker/architecture' })
    await screen.findByRole('link', { name: 'Architecture: Project Tracker' })
    expect(screen.queryByRole('link', { name: /Worker container/ })).toBeNull()
    fireEvent.click(screen.getByText('ADRs'))
    // A folder is not selectable: a click on its title does not open it either; the switcher does.
    const switcher = screen
      .getByText('ADRs')
      .closest('.ant-tree-treenode')
      ?.querySelector('.ant-tree-switcher')
    fireEvent.click(switcher!)
    expect(await screen.findByRole('link', { name: /Worker container/ })).toBeInTheDocument()
  })

  it('calls onNavigate when a page link is followed', async () => {
    const onNavigate = vi.fn()
    renderTree({ variant: 'drawer', onNavigate })
    fireEvent.click(await screen.findByRole('link', { name: 'MCP setup' }))
    expect(onNavigate).toHaveBeenCalledTimes(1)
  })

  it('renders a markup title as literal text', async () => {
    renderTree({}, () =>
      json(200, { pages: [row('product/x', '<img src=x onerror=alert(1)>', { source: 'team' })] }),
    )
    expect(await screen.findByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })

  it('tags only Proposed and Superseded ADRs, and greys a superseded title', async () => {
    renderTree({ currentPath: 'tracker/adr/0016-worker' })
    const superseded = await screen.findByRole('link', { name: /MCP tool budget$|0006/ })
    expect(superseded).toHaveTextContent('Superseded')
    expect(within(superseded).getByText('MCP tool budget')).toHaveClass('ant-typography-secondary')
    const proposed = screen.getByRole('link', { name: /MCP tool budget raised/ })
    expect(proposed).toHaveTextContent('Proposed')
    expect(within(proposed).getByText('MCP tool budget raised')).not.toHaveClass(
      'ant-typography-secondary',
    )
    const accepted = screen.getByRole('link', { name: /Worker container/ })
    expect(accepted).not.toHaveTextContent('Accepted')
    expect(screen.queryByText('Accepted')).toBeNull()
  })

  it('tags a lead-only page node Lead only', async () => {
    renderTree({}, () =>
      json(200, {
        pages: [
          row('lead/plans', 'Plans', { source: 'team', visibility: 'lead' }),
          row('product/x', 'Shared', { source: 'team' }),
        ],
      }),
    )
    const plans = await screen.findByRole('link', { name: /Plans/ })
    expect(plans).toHaveTextContent('Lead only')
    expect(screen.getByRole('link', { name: 'Shared' })).not.toHaveTextContent('Lead only')
  })

  it('shows an 8-row skeleton while the tree loads', () => {
    const { container } = renderTree({}, () => new Promise<Response>(() => {}))
    const skeleton = container.querySelector('.ant-skeleton.ant-skeleton-active')
    expect(skeleton).not.toBeNull()
    expect(skeleton?.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(8)
  })

  it('shows No docs yet when there are no pages at all', async () => {
    renderTree({ variant: 'landing' }, () => json(200, { pages: [] }))
    expect(await screen.findByText('No docs yet')).toBeInTheDocument()
    expect(
      screen.getByText('The repo docs show up here after the next release syncs them.'),
    ).toBeInTheDocument()
  })

  it('says it could not load the docs, and Reload docs fetches again', async () => {
    let calls = 0
    renderTree({}, () => {
      calls += 1
      return calls === 1
        ? json(500, { detail: 'boom', code: 'internal_error' })
        : json(200, { pages: ROWS })
    })
    expect(await screen.findByText("Couldn't load the docs.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload docs' }))
    expect(await screen.findByRole('link', { name: 'MCP setup' })).toBeInTheDocument()
    expect(calls).toBe(2)
  })
})

