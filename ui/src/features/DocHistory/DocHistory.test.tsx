import type { ReactNode } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { DocPage, DocVersion, DocVersionList, DocVersionRow } from '@/entities/Doc'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { DocHistoryDrawer } from './DocHistoryDrawer'
import { VersionBanner } from './VersionBanner'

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

const LENA = { id: 1, name: 'Lena', username: 'lena' }

const page = (over: Partial<DocPage> = {}): DocPage => ({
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
  version: 3,
  revision: 5,
  author: LENA,
  updated_at: '2026-11-08T13:20:00Z',
  archived: false,
  archived_at: null,
  ...over,
})

const row = (over: Partial<DocVersionRow> = {}): DocVersionRow => ({
  version: 1,
  title: 'Login flow',
  author: LENA,
  created_at: '2026-11-01T10:00:00Z',
  change_note: null,
  source_ref: null,
  status: null,
  visibility: 'team',
  ...over,
})

const history = (versions: DocVersionRow[], current = 3): DocVersionList => ({
  page_id: 12,
  path: 'product/login-flow',
  title: 'Login flow',
  current_version: current,
  versions,
})

const version = (over: Partial<DocVersion> = {}): DocVersion => ({
  page_id: 12,
  path: 'product/login-flow',
  kind: 'adr',
  source: 'team',
  version: 1,
  current_version: 3,
  title: 'Login flow (first draft)',
  body_md: '## Draft\n\nOld text.\n',
  sections: [{ anchor: 'draft', heading: 'Draft', level: 2 }],
  status: 'superseded',
  superseded_by: { path: 'product/adr/0002-new-login', title: 'New login' },
  spec_labels: ['spec:login'],
  visibility: 'lead',
  author: LENA,
  created_at: '2026-11-01T10:00:00Z',
  change_note: null,
  source_ref: null,
  ...over,
})

const fetchMock = vi.fn()
const requests: string[] = []
const bodies: unknown[] = []

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  bodies.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  clearAccessToken()
})

const LocationProbe = () => {
  const location = useLocation()
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>
}

/** A lead's screen answered by `METHOD /path` routes; unknown routes are 404 not_found. */
const renderWith = (
  ui: ReactNode,
  routes: Record<string, (req: Request) => Response | Promise<Response>>,
  url = '/docs/product/login-flow',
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
      role: 'lead',
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
    requests.push(`${req.method} ${path}`)
    if (req.method !== 'GET') bodies.push(await req.clone().json())
    const handler = routes[`${req.method} ${path}`]
    if (handler) return handler(req)
    return json(404, { detail: 'Not found', code: 'not_found' })
  })
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[url]}>
        <App>
          {ui}
          <LocationProbe />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

/** Open modals (a closing one keeps its `-leave` class in jsdom). */
const openDialogs = () =>
  screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

const VERSIONS = 'GET /docs/pages/12/versions'

describe('DocHistoryDrawer', () => {
  it('lists every version newest first with Current, authors, notes and the Lead only tag', async () => {
    renderWith(<DocHistoryDrawer page={page()} open onClose={() => {}} />, {
      [VERSIONS]: () =>
        json(
          200,
          history([
            row({ version: 1, author: null, source_ref: 'a1b2c3d4e5f6a7b8', created_at: '2026-11-01T10:00:00Z' }),
            row({ version: 3, change_note: 'Fixed the token example', created_at: '2026-11-08T13:20:00Z' }),
            row({ version: 2, visibility: 'lead', created_at: '2026-11-05T09:00:00Z' }),
          ]),
        ),
    })
    const rows = await screen.findAllByTestId('doc-version-row')
    expect(rows.map((r) => within(r).getByText(/^Version \d$/).textContent)).toEqual([
      'Version 3',
      'Version 2',
      'Version 1',
    ])
    // The latest: Current, its author and note, no View.
    expect(within(rows[0]).getByText('Current')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Lena')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Fixed the token example')).toBeInTheDocument()
    expect(within(rows[0]).getByText(formatTimestamp('2026-11-08T13:20:00Z'))).toBeInTheDocument()
    expect(within(rows[0]).queryByRole('button', { name: /View/ })).toBeNull()
    // A version without a note, saved as lead-only.
    expect(within(rows[1]).getByText('No note')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Lead only')).toBeInTheDocument()
    expect(within(rows[1]).queryByText('Current')).toBeNull()
    // A repo sync: Repo and the short ref, never "No note".
    expect(within(rows[2]).getByText('Repo')).toBeInTheDocument()
    expect(within(rows[2]).getByText('a1b2c3d')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Synced from the repo')).toBeInTheDocument()
    expect(within(rows[2]).queryByText('No note')).toBeNull()
    expect(within(rows[0]).queryByText('Lead only')).toBeNull()
    expect(screen.queryByText('This is the first version.')).toBeNull()
  })

  it('credits the generator, not the repo, on a generated page (D-10)', async () => {
    renderWith(
      <DocHistoryDrawer
        page={page({ source: 'generated', path: 'generated/db-schema', author: null })}
        open
        onClose={() => {}}
      />,
      {
        [VERSIONS]: () =>
          json(
            200,
            history(
              [
                row({ version: 2, author: null, source_ref: 'f00dfacecafe1234', created_at: '2026-11-14T03:10:00Z' }),
                row({ version: 1, author: null, source_ref: null, created_at: '2026-11-13T03:10:00Z' }),
              ],
              2,
            ),
          ),
      },
    )
    const rows = await screen.findAllByTestId('doc-version-row')
    expect(rows).toHaveLength(2)
    expect(within(rows[0]).getByText('Generator')).toBeInTheDocument()
    expect(within(rows[0]).getByText('f00dfac')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Generated from the schema')).toBeInTheDocument()
    // A local generation (the dev CLI) has no commit: the label alone.
    expect(within(rows[1]).getByText('Generator')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Generated from the schema')).toBeInTheDocument()
    for (const r of rows) {
      expect(within(r).queryByText('Repo')).toBeNull()
      expect(within(r).queryByText('Synced from the repo')).toBeNull()
      expect(within(r).queryByText('No note')).toBeNull()
    }
  })

  it('titles the drawer History with the page title under it', async () => {
    renderWith(<DocHistoryDrawer page={page()} open onClose={() => {}} />, {
      [VERSIONS]: () => json(200, history([row({ version: 3 })])),
    })
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('History')).toBeInTheDocument()
    expect(within(dialog).getAllByText('Login flow').length).toBeGreaterThan(0)
  })

  it('View opens that version and closes the drawer', async () => {
    const onClose = vi.fn()
    renderWith(<DocHistoryDrawer page={page()} open onClose={onClose} />, {
      [VERSIONS]: () => json(200, history([row({ version: 3 }), row({ version: 2 })])),
    })
    fireEvent.click(await screen.findByRole('button', { name: 'View version 2' }))
    expect(onClose).toHaveBeenCalled()
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow?version=2'),
    )
  })

  it('shows a 4-row skeleton while the history loads', async () => {
    renderWith(<DocHistoryDrawer page={page()} open onClose={() => {}} />, {
      [VERSIONS]: () => new Promise<Response>(() => {}),
    })
    const dialog = await screen.findByRole('dialog')
    const skeleton = dialog.querySelector('.ant-skeleton.ant-skeleton-active')
    expect(skeleton).not.toBeNull()
    expect(skeleton?.querySelectorAll('.ant-skeleton-paragraph > li')).toHaveLength(4)
  })

  it("says it couldn't load the history, and Reload history fetches again", async () => {
    let calls = 0
    renderWith(<DocHistoryDrawer page={page()} open onClose={() => {}} />, {
      [VERSIONS]: () => {
        calls += 1
        return calls === 1
          ? json(500, { detail: 'boom', code: 'internal_error' })
          : json(200, history([row({ version: 3 })]))
      },
    })
    expect(await screen.findByText("Couldn't load the history.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Reload history' }))
    expect(await screen.findByText('Version 3')).toBeInTheDocument()
    expect(requests.filter((r) => r === VERSIONS)).toHaveLength(2)
  })

  it('with one version shows the Current row and says it is the first', async () => {
    renderWith(<DocHistoryDrawer page={page({ version: 1 })} open onClose={() => {}} />, {
      [VERSIONS]: () => json(200, history([row({ version: 1 })], 1)),
    })
    expect(await screen.findByText('This is the first version.')).toBeInTheDocument()
    expect(screen.getAllByTestId('doc-version-row')).toHaveLength(1)
    expect(screen.getByText('Current')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /View/ })).toBeNull()
  })

  it('loads nothing while closed', () => {
    renderWith(<DocHistoryDrawer page={page()} open={false} onClose={() => {}} />, {})
    expect(requests).toEqual([])
  })
})

const SAVE = 'PUT /docs/pages/12'

describe('VersionBanner', () => {
  it('says which version is shown and who saved it', () => {
    renderWith(<VersionBanner page={page()} version={version()} />, {})
    expect(screen.getByText("You're viewing version 1 of 3.")).toBeInTheDocument()
    expect(
      screen.getByText(`Saved by Lena on ${formatTimestamp('2026-11-01T10:00:00Z')}.`),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Restore this version' })).toBeInTheDocument()
  })

  it('on a repo page says it was synced and offers no Restore', () => {
    renderWith(
      <VersionBanner
        page={page({ source: 'repo', path: 'tracker/architecture' })}
        version={version({ author: null, source: 'repo', source_ref: 'a1b2c3d' })}
      />,
      {},
    )
    expect(
      screen.getByText(`Synced from the repo on ${formatTimestamp('2026-11-01T10:00:00Z')}.`),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Back to the current version' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Restore this version' })).toBeNull()
  })

  it('on a generated page says it was generated and offers no Restore', () => {
    renderWith(
      <VersionBanner
        page={page({ source: 'generated', path: 'generated/db-schema', author: null })}
        version={version({ author: null, source: 'generated', source_ref: 'f00dfacecafe1234' })}
      />,
      {},
    )
    expect(
      screen.getByText(`Generated from the schema on ${formatTimestamp('2026-11-01T10:00:00Z')}.`),
    ).toBeInTheDocument()
    expect(screen.queryByText(/Synced from the repo/)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Restore this version' })).toBeNull()
  })

  it('Back to the current version opens the page without the version', async () => {
    renderWith(<VersionBanner page={page()} version={version()} />, {}, '/docs/product/login-flow?version=1')
    fireEvent.click(screen.getByRole('button', { name: 'Back to the current version' }))
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow'),
    )
  })

  it('Keep current version sends nothing', async () => {
    renderWith(<VersionBanner page={page()} version={version()} />, {})
    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const dialog = openDialogs()[0]
    expect(dialog).toHaveTextContent('Restore version 1?')
    expect(dialog).toHaveTextContent(
      'Its content is saved as a new version 4. Nothing in the history is lost.',
    )
    // Not destructive: a plain primary OK.
    expect(within(dialog).getByRole('button', { name: 'Restore version' }).className).not.toMatch(
      /dangerous/,
    )
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep current version' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(requests).toEqual([])
  })

  it("Restore version saves that version's fields with the note and the current revision", async () => {
    renderWith(
      <VersionBanner page={page()} version={version()} />,
      { [SAVE]: () => json(200, { changed: true, page: page({ version: 4, revision: 6 }) }) },
      '/docs/product/login-flow?version=1',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Restore version' }))
    expect(await screen.findByText('Restored version 1 as version 4.')).toBeInTheDocument()
    expect(requests).toEqual([SAVE])
    expect(bodies[0]).toEqual({
      title: 'Login flow (first draft)',
      body_md: '## Draft\n\nOld text.\n',
      status: 'superseded',
      superseded_by: 'product/adr/0002-new-login',
      spec_labels: ['spec:login'],
      visibility: 'lead',
      change_note: 'Restored version 1',
      revision: 5,
    })
    await waitFor(() =>
      expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow'),
    )
  })

  it('a plain page restores with its empty status kept and superseded-by cleared', async () => {
    renderWith(
      <VersionBanner
        page={page()}
        version={version({ kind: 'page', status: null, superseded_by: null, visibility: 'team' })}
      />,
      { [SAVE]: () => json(200, { changed: true, page: page({ version: 4, revision: 6 }) }) },
    )
    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Restore version' }))
    await screen.findByText('Restored version 1 as version 4.')
    expect(bodies[0]).toMatchObject({ status: null, superseded_by: '', visibility: 'team' })
  })

  it('a stale restore warns, keeps the banner and stays on the version', async () => {
    renderWith(
      <VersionBanner page={page()} version={version()} />,
      {
        [SAVE]: () =>
          json(409, { detail: 'stale', code: 'stale_doc', revision: 7 }),
      },
      '/docs/product/login-flow?version=1',
    )
    fireEvent.click(screen.getByRole('button', { name: 'Restore this version' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Restore version' }))
    expect(
      await screen.findByText('Someone else saved this page. Reload to see their version.'),
    ).toBeInTheDocument()
    expect(screen.getByText("You're viewing version 1 of 3.")).toBeInTheDocument()
    expect(screen.getByTestId('location').textContent).toBe('/docs/product/login-flow?version=1')
  })

  it('offers no Restore when the URL names the current version', () => {
    renderWith(<VersionBanner page={page()} version={version({ version: 3 })} />, {})
    expect(screen.queryByRole('button', { name: 'Restore this version' })).toBeNull()
  })
})
