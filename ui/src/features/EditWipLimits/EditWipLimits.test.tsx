import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { WipLimitsControl } from './WipLimitsControl'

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

// AntD measures some components; jsdom has no ResizeObserver.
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

const DEFAULTS = { person_limit: 1, blocked_extra: 1, review_limit: 5 }

type Settings = Record<string, unknown> & { revision: number }

const settings = (over: Record<string, unknown> = {}): Settings => ({
  wip: { ...DEFAULTS },
  defaults: { ...DEFAULTS },
  overridden: { person_limit: false, blocked_extra: false, review_limit: false },
  overrides: [],
  revision: 1,
  updated_at: null,
  updated_by: null,
  history: [],
  ...over,
})

const PEOPLE = [
  { id: 1, name: 'Andrew' },
  { id: 2, name: 'Olya' },
  { id: 3, name: 'Ivan' },
]

type Handler = (path: string, method: string, body: unknown) => Response | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; body: unknown }[] = []

const serve = (handler: Handler = () => undefined, initial: Settings = settings()) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const path = url.pathname.replace(/^\/api\/v1/, '')
    const text = req.method === 'GET' ? '' : await req.text()
    const body = text ? (JSON.parse(text) as unknown) : undefined
    requests.push({ method: req.method, path, body })
    const res = handler(path, req.method, body)
    if (res) return res
    if (path === '/team/settings' && req.method === 'GET') return json(200, initial)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const patches = () => requests.filter((r) => r.method === 'PATCH' && r.path === '/team/settings')
const settingsGets = () =>
  requests.filter((r) => r.method === 'GET' && r.path === '/team/settings').length

const OVERRIDES = [
  {
    user_id: 2,
    name: 'Olya',
    person_limit: 2,
    updated_at: '2026-11-08T11:02:00Z',
    updated_by: { id: 1, name: 'Andrew' },
  },
  {
    user_id: 3,
    name: 'Ivan',
    person_limit: 3,
    updated_at: '2026-11-08T11:02:00Z',
    updated_by: { id: 1, name: 'Andrew' },
  },
]

/** Review queue stored at 7 (the env default is 5), nothing else stored. */
const reviewOverridden = (over: Record<string, unknown> = {}) =>
  settings({
    wip: { ...DEFAULTS, review_limit: 7 },
    overridden: { person_limit: false, blocked_extra: false, review_limit: true },
    revision: 3,
    ...over,
  })

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } })

// After a save the button's loading icon stays in jsdom (its leave motion never ends), so its name
// can read "loadingSave limits"; the regex finds it either way.
const saveButton = () => screen.getByRole('button', { name: /Save limits$/ })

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

const optionLabels = () =>
  Array.from(document.querySelectorAll('.ant-select-item-option')).map((o) => o.textContent)

const openOverrides = () => fireEvent.click(screen.getByText('Per-person limits'))

const renderControl = (role: 'lead' | 'member' = 'lead') => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: 'andrew',
      name: 'Andrew',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  render(
    <Provider store={store}>
      <App>
        <WipLimitsControl people={PEOPLE} />
      </App>
    </Provider>,
  )
  return store
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
  viewport(1280)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  clearAccessToken()
})

describe('WipLimitsControl', () => {
  it('lets a lead raise the review queue to 7 and saves only that field with the loaded revision', async () => {
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(
            200,
            settings({
              wip: { ...DEFAULTS, review_limit: 7 },
              overridden: { person_limit: false, blocked_extra: false, review_limit: true },
              revision: 2,
            }),
          )
        : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Review queue')
    expect(screen.getByText('WIP limits')).toBeInTheDocument()
    expect(
      screen.getByText('Soft limits: people get a warning, nothing is blocked.'),
    ).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Save limits' })
    expect(save).toBeDisabled()

    const review = screen.getByLabelText('Review queue')
    fireEvent.change(review, { target: { value: '7' } })
    expect(save).toBeEnabled()
    fireEvent.click(save)

    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()).toHaveLength(1)
    expect(patches()[0].body).toEqual({ revision: 1, wip: { review_limit: 7 } })
    // The PATCH invalidates TeamSettings: the control refetches the limits.
    await waitFor(() => expect(settingsGets()).toBeGreaterThanOrEqual(2))
  })

  it('shows a member the limits as one line, with nothing to edit', async () => {
    serve()
    renderControl('member')
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('spinbutton')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Save limits' })).not.toBeInTheDocument()
  })

  it('says Default for a field on the env default and offers Reset to default on a stored one', async () => {
    let current = reviewOverridden()
    serve((path, method) => {
      if (path !== '/team/settings') return undefined
      if (method === 'PATCH') current = settings({ revision: 4 })
      return json(200, current)
    })
    renderControl('lead')
    await screen.findByLabelText('Per person')
    const helpers = () => screen.getAllByTestId(/^wip-helper-/).map((h) => h.textContent)
    expect(helpers()).toEqual(['Default', 'Default', 'Default 5 · Reset to default'])

    fireEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
    expect(screen.getByText('Default — saves on Save limits.')).toBeInTheDocument()
    // The env default shows in the field until the Save.
    expect(screen.getByLabelText('Review queue')).toHaveValue('5')
    fireEvent.click(saveButton())

    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()[0].body).toEqual({ revision: 3, wip: { review_limit: null } })
    await waitFor(() => expect(helpers()).toEqual(['Default', 'Default', 'Default']))
  })

  it('drops a staged reset when the lead types a value, and Discard changes restores the loaded state', async () => {
    serve(undefined, reviewOverridden({ overrides: OVERRIDES }))
    renderControl('lead')
    await screen.findByLabelText('Per person')
    fireEvent.click(screen.getByRole('button', { name: 'Reset to default' }))
    type('Review queue', '9')
    expect(screen.queryByText('Default — saves on Save limits.')).not.toBeInTheDocument()
    type('Per person', '2')
    openOverrides()
    fireEvent.click(await screen.findByRole('button', { name: "Remove Olya's limit" }))
    expect(screen.getByText(/^Unsaved changes/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByLabelText('Review queue')).toHaveValue('7')
    expect(screen.getByLabelText('Per person')).toHaveValue('1')
    expect(screen.getByLabelText("Olya's limit")).toHaveValue('2')
    expect(screen.queryByText(/^Unsaved changes/)).not.toBeInTheDocument()
    expect(saveButton()).toBeDisabled()
  })

  it('refuses an empty field on the client with its range and sends nothing', async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Per person', '')
    fireEvent.click(saveButton())
    expect(await screen.findByText('Enter a number from 1 to 5.')).toBeInTheDocument()
    expect(screen.getByLabelText('Per person')).toHaveAttribute('aria-invalid', 'true')
    expect(patches()).toHaveLength(0)
  })

  it('keeps the staged values on stale_settings until Reload limits loads the latest', async () => {
    let current = settings()
    serve((path, method) => {
      if (path !== '/team/settings') return undefined
      if (method === 'PATCH') {
        return json(409, { detail: 'stale', code: 'stale_settings', revision: 2 })
      }
      return json(200, current)
    })
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '8')
    current = settings({ wip: { ...DEFAULTS, review_limit: 6 }, revision: 2 })
    fireEvent.click(saveButton())

    expect(
      await screen.findByText('Someone changed the limits. Reload to see the latest.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Review queue')).toHaveValue('8')

    fireEvent.click(screen.getByRole('button', { name: 'Reload limits' }))
    await waitFor(() => expect(screen.getByLabelText('Review queue')).toHaveValue('6'))
    expect(
      screen.queryByText('Someone changed the limits. Reload to see the latest.'),
    ).not.toBeInTheDocument()
    expect(saveButton()).toBeDisabled()
  })

  it('drops the stale alert when Discard changes lets the already refetched limits in', async () => {
    let current = settings()
    serve((path, method) => {
      if (path !== '/team/settings') return undefined
      if (method === 'PATCH') {
        return json(409, { detail: 'stale', code: 'stale_settings', revision: 2 })
      }
      return json(200, current)
    })
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '8')
    current = settings({ wip: { ...DEFAULTS, review_limit: 6 }, revision: 2 })
    fireEvent.click(saveButton())
    const stale = 'Someone changed the limits. Reload to see the latest.'
    expect(await screen.findByText(stale)).toBeInTheDocument()
    // The 409 invalidates TeamSettings; the refetch lands but is not adopted under staged values.
    await waitFor(() => expect(settingsGets()).toBeGreaterThanOrEqual(2))

    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    await waitFor(() => expect(screen.getByLabelText('Review queue')).toHaveValue('6'))
    expect(screen.queryByText(stale)).not.toBeInTheDocument()
  })

  it('keeps the staged values and the stale alert when Reload limits fails', async () => {
    let failGet = false
    serve((path, method) => {
      if (path !== '/team/settings') return undefined
      if (method === 'PATCH') {
        return json(409, { detail: 'stale', code: 'stale_settings', revision: 2 })
      }
      return failGet ? json(500, { detail: 'boom' }) : json(200, settings())
    })
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '8')
    failGet = true
    fireEvent.click(saveButton())
    const stale = 'Someone changed the limits. Reload to see the latest.'
    expect(await screen.findByText(stale)).toBeInTheDocument()

    const before = settingsGets()
    fireEvent.click(screen.getByRole('button', { name: 'Reload limits' }))
    await waitFor(() => expect(settingsGets()).toBeGreaterThan(before))
    expect(await screen.findByText('Something went wrong. Try again.')).toBeInTheDocument()
    expect(screen.getByText(stale)).toBeInTheDocument()
    expect(screen.getByLabelText('Review queue')).toHaveValue('8')
    expect(saveButton()).toBeEnabled()
  })

  it('puts invalid_wip_limit under the field it names, with the client range', async () => {
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(422, {
            detail: 'review_limit is a whole number from 1 to 99.',
            code: 'invalid_wip_limit',
            field: 'review_limit',
            min: 1,
            max: 99,
          })
        : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '12')
    fireEvent.click(saveButton())
    expect(await screen.findByText('Use a whole number from 1 to 20.')).toBeInTheDocument()
    expect(screen.queryByText(/1 to 99/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('Review queue')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByLabelText('Per person')).not.toHaveAttribute('aria-invalid', 'true')
  })

  it('keeps the per-person limits collapsed and says when there are none', async () => {
    serve()
    renderControl('lead')
    await screen.findByText('Per-person limits')
    expect(screen.getByText('None')).toBeInTheDocument()
    expect(
      screen.queryByText('No personal limits. Everyone uses the team limit.'),
    ).not.toBeInTheDocument()
    openOverrides()
    expect(
      await screen.findByText('No personal limits. Everyone uses the team limit.'),
    ).toBeInTheDocument()
  })

  it('adds and removes personal limits and sends only the changed overrides', async () => {
    serve(
      (path, method) =>
        path === '/team/settings' && method === 'PATCH'
          ? json(200, settings({ revision: 5 }))
          : undefined,
      settings({ wip: { ...DEFAULTS, person_limit: 2 }, overrides: OVERRIDES, revision: 4 }),
    )
    renderControl('lead')
    expect(await screen.findByText('Olya 2, Ivan 3')).toBeInTheDocument()
    openOverrides()
    expect(await screen.findByLabelText("Olya's limit")).toHaveValue('2')
    // The new limit starts at the team per-person limit + 1.
    expect(screen.getByLabelText('New personal limit')).toHaveValue('3')

    fireEvent.mouseDown(screen.getByLabelText('Teammate'))
    await waitFor(() => expect(optionLabels()).toEqual(['Andrew']))
    await pickOption('Teammate', 'Andrew')
    fireEvent.click(screen.getByRole('button', { name: 'Add override' }))
    expect(screen.getByLabelText("Andrew's limit")).toHaveValue('3')

    fireEvent.click(screen.getByRole('button', { name: "Remove Olya's limit" }))
    expect(screen.queryByLabelText("Olya's limit")).not.toBeInTheDocument()
    fireEvent.click(saveButton())

    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()[0].body).toEqual({
      revision: 4,
      overrides: [
        { user_id: 1, person_limit: 3 },
        { user_id: 2, person_limit: null },
      ],
    })
  })

  it('keeps a pending Add-override selection when a team write refetches the limits', async () => {
    serve(undefined, settings({ overrides: OVERRIDES }))
    const store = renderControl('lead')
    await screen.findByText('Olya 2, Ivan 3')
    openOverrides()
    await pickOption('Teammate', 'Andrew')
    type('New personal limit', '4')

    // Any ticket write invalidates 'team'; the refetch answers the same revision.
    const before = settingsGets()
    store.dispatch(rtkApi.util.invalidateTags(['team']))
    await waitFor(() => expect(settingsGets()).toBeGreaterThan(before))
    await new Promise((r) => setTimeout(r, 50))

    expect(screen.getByLabelText('New personal limit')).toHaveValue('4')
    const select = screen.getByLabelText('Teammate').closest('.ant-select') as HTMLElement
    expect(within(select).getByText('Andrew')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add override' })).toBeEnabled()
    // Staged and complete, so Save limits would save it; Discard changes clears it.
    expect(screen.getByText(/^Unsaved changes/)).toBeInTheDocument()
    expect(saveButton()).toBeEnabled()
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByLabelText('New personal limit')).toHaveValue('2')
    expect(screen.getByRole('button', { name: 'Add override' })).toBeDisabled()
    expect(saveButton()).toBeDisabled()
  })

  it('saves a complete pending Add row with the rest, as if Add override had been clicked', async () => {
    serve(
      (path, method) =>
        path === '/team/settings' && method === 'PATCH'
          ? json(200, settings({ wip: { ...DEFAULTS, person_limit: 3 }, revision: 2 }))
          : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Per person', '3')
    openOverrides()
    await pickOption('Teammate', 'Andrew')
    type('New personal limit', '4')
    expect(screen.queryByText('Add or clear the new override first.')).not.toBeInTheDocument()
    fireEvent.click(saveButton())

    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()).toHaveLength(1)
    expect(patches()[0].body).toEqual({
      revision: 1,
      wip: { person_limit: 3 },
      overrides: [{ user_id: 1, person_limit: 4 }],
    })
  })

  it('saves a complete Add row when it is the only change', async () => {
    serve(
      (path, method) =>
        path === '/team/settings' && method === 'PATCH'
          ? json(200, settings({ revision: 2 }))
          : undefined,
    )
    renderControl('lead')
    await screen.findByText('Per-person limits')
    openOverrides()
    await pickOption('Teammate', 'Olya')
    expect(saveButton()).toBeEnabled()
    fireEvent.click(saveButton())
    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()[0].body).toEqual({
      revision: 1,
      overrides: [{ user_id: 2, person_limit: 2 }],
    })
  })

  it('puts a refused pending Add row on its own row', async () => {
    serve(
      (path, method) =>
        path === '/team/settings' && method === 'PATCH'
          ? json(422, { detail: 'no', code: 'invalid_wip_override', user_id: 3 })
          : undefined,
    )
    renderControl('lead')
    await screen.findByText('Per-person limits')
    openOverrides()
    await pickOption('Teammate', 'Ivan')
    fireEvent.click(saveButton())
    const line = "That person can't get a personal limit. Pick an active teammate."
    const row = (await screen.findByText(line)).closest('[data-override-row]') as HTMLElement
    expect(within(row).getByLabelText("Ivan's limit")).toHaveValue('2')
  })

  it('blocks Save limits with a hint while the Add row is incomplete, until it is cleared', async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '6')
    openOverrides()
    await pickOption('Teammate', 'Andrew')
    type('New personal limit', '')

    const hint = 'Add or clear the new override first.'
    expect(screen.getByText(hint)).toBeInTheDocument()
    expect(saveButton()).toBeDisabled()
    expect(saveButton()).toHaveAttribute('aria-describedby', 'wip-add-pending')
    fireEvent.click(saveButton())
    expect(patches()).toHaveLength(0)

    // Clearing the teammate clears the whole row: the number goes back to the prefill.
    const select = screen.getByLabelText('Teammate').closest('.ant-select') as HTMLElement
    fireEvent.mouseDown(select.querySelector('.ant-select-clear') as HTMLElement)
    await waitFor(() => expect(screen.queryByText(hint)).not.toBeInTheDocument())
    expect(screen.getByLabelText('New personal limit')).toHaveValue('2')
    expect(saveButton()).toBeEnabled()
  })

  it('blocks Save limits while a number is typed in the Add row with no teammate; Clear gets out', async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '6')
    openOverrides()
    type('New personal limit', '4')
    expect(screen.getByText('Add or clear the new override first.')).toBeInTheDocument()
    expect(saveButton()).toBeDisabled()

    // The row's own Clear link (R3 WR-01): the row goes back to the prefill, Save comes back.
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.queryByText('Add or clear the new override first.')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Clear' })).not.toBeInTheDocument()
    expect(screen.getByLabelText('New personal limit')).toHaveValue('2')
    expect(saveButton()).toBeEnabled()
    fireEvent.click(saveButton())
    await waitFor(() => expect(patches()).toHaveLength(1))
    expect(patches()[0].body).not.toHaveProperty('overrides')
  })

  it('keeps the Per-person panel open while an incomplete Add row blocks Save (R3 IN-03)', async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    openOverrides()
    type('New personal limit', '4')
    const header = screen.getByRole('button', { name: /Per-person limits/ })
    expect(header).toHaveAttribute('aria-expanded', 'true')
    // Collapsing it while the row blocks Save leaves it open, the hint's row on screen.
    fireEvent.click(screen.getByText('Per-person limits'))
    expect(header).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Add or clear the new override first.')).toBeInTheDocument()
    // Once cleared, the panel collapses as asked before.
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    fireEvent.click(screen.getByText('Per-person limits'))
    expect(header).toHaveAttribute('aria-expanded', 'false')
  })

  it('counts an Add row with no teammate and an empty number as cleared', async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '6')
    openOverrides()
    type('New personal limit', '4')
    expect(saveButton()).toBeDisabled()
    type('New personal limit', '')
    expect(screen.queryByText('Add or clear the new override first.')).not.toBeInTheDocument()
    expect(saveButton()).toBeEnabled()
    fireEvent.click(saveButton())
    await waitFor(() => expect(patches()).toHaveLength(1))
    expect(patches()[0].body).not.toHaveProperty('overrides')
  })

  it('never lets an older cached answer replace the one a save returned', async () => {
    // The read keeps answering revision 1 (a lagging read) after the PATCH saved revision 2.
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(
            200,
            settings({
              wip: { ...DEFAULTS, review_limit: 7 },
              overridden: { person_limit: false, blocked_extra: false, review_limit: true },
              revision: 2,
            }),
          )
        : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Review queue')
    type('Review queue', '7')
    fireEvent.click(saveButton())
    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    await waitFor(() => expect(settingsGets()).toBeGreaterThanOrEqual(2))
    await new Promise((r) => setTimeout(r, 50))

    expect(screen.getByLabelText('Review queue')).toHaveValue('7')
    expect(screen.getByTestId('wip-helper-review_limit')).toHaveTextContent(
      'Default 5 · Reset to default',
    )
    expect(saveButton()).toBeDisabled()
  })

  it('caps the prefilled personal limit at 5', async () => {
    serve(undefined, settings({ wip: { ...DEFAULTS, person_limit: 5 } }))
    renderControl('lead')
    await screen.findByText('Per-person limits')
    openOverrides()
    expect(await screen.findByLabelText('New personal limit')).toHaveValue('5')
  })

  it('shows invalid_wip_override under its row, or as a toast when the row is gone', async () => {
    let answer: Record<string, unknown> = {
      detail: 'no',
      code: 'invalid_wip_override',
      user_id: 3,
    }
    serve(
      (path, method) =>
        path === '/team/settings' && method === 'PATCH' ? json(422, answer) : undefined,
      settings({ overrides: OVERRIDES }),
    )
    renderControl('lead')
    await screen.findByText('Olya 2, Ivan 3')
    openOverrides()
    type("Ivan's limit", '4')
    fireEvent.click(saveButton())
    const line = "That person can't get a personal limit. Pick an active teammate."
    const row = (await screen.findByText(line)).closest('[data-override-row]') as HTMLElement
    expect(within(row).getByLabelText("Ivan's limit")).toBeInTheDocument()

    // A user whose row is not staged (here: never was): the line comes as a toast instead.
    answer = { detail: 'no', code: 'invalid_wip_override', user_id: 9 }
    fireEvent.click(saveButton())
    await waitFor(() => expect(patches()).toHaveLength(2))
    await waitFor(() => {
      const shown = screen.getAllByText(line)
      expect(shown).toHaveLength(1)
      expect(shown[0].closest('.ant-message')).not.toBeNull()
    })
  })

  it('shows forbidden as a toast', async () => {
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(403, { detail: 'no', code: 'forbidden' })
        : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '6')
    fireEvent.click(saveButton())
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
  })

  it('shows Save limits loading, makes the fields read-only and ignores a second click', async () => {
    let release: (r: Response) => void = () => {}
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? (new Promise<Response>((r) => {
            release = r
          }) as unknown as Response)
        : undefined,
    )
    renderControl('lead')
    await screen.findByLabelText('Per person')
    type('Review queue', '6')
    fireEvent.click(saveButton())
    await waitFor(() => expect(saveButton()).toHaveClass('ant-btn-loading'))
    expect(screen.getByLabelText('Review queue')).toHaveAttribute('readonly')
    expect(screen.getByLabelText('Per person')).toHaveAttribute('readonly')
    fireEvent.click(saveButton())
    await waitFor(() => expect(patches()).toHaveLength(1))
    release(json(200, settings({ wip: { ...DEFAULTS, review_limit: 6 }, revision: 2 })))
    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    expect(patches()).toHaveLength(1)
  })

  it('shows a one-row skeleton while the limits load', () => {
    fetchMock.mockReturnValue(new Promise(() => {}))
    renderControl('lead')
    expect(document.querySelectorAll('.ant-skeleton')).toHaveLength(1)
    expect(document.querySelectorAll('.ant-skeleton-paragraph li')).toHaveLength(1)
  })

  it("says Couldn't load the WIP limits with Reload limits when the read fails", async () => {
    let fail = true
    serve((path) =>
      path === '/team/settings' && fail ? json(500, { detail: 'boom' }) : undefined,
    )
    renderControl('member')
    expect(await screen.findByText("Couldn't load the WIP limits.")).toBeInTheDocument()
    expect(screen.getByText('Check your connection and try again.')).toBeInTheDocument()
    fail = false
    fireEvent.click(screen.getByRole('button', { name: 'Reload limits' }))
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5'),
    ).toBeInTheDocument()
  })

  it('leaves out the blocked part of the line when the extra is 0', async () => {
    serve(undefined, settings({ wip: { person_limit: 2, blocked_extra: 0, review_limit: 5 } }))
    renderControl('member')
    expect(
      await screen.findByText('WIP limits: 2 per person · review queue 5'),
    ).toBeInTheDocument()
  })

  it('collapses the lead card to the line and Edit limits below md, and again after a save', async () => {
    viewport(375)
    serve((path, method) =>
      path === '/team/settings' && method === 'PATCH'
        ? json(200, settings({ wip: { ...DEFAULTS, review_limit: 6 }, revision: 2 }))
        : undefined,
    )
    renderControl('lead')
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5'),
    ).toBeInTheDocument()
    expect(screen.queryByLabelText('Review queue')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Edit limits' }))
    expect(screen.getByLabelText('Review queue')).toBeInTheDocument()
    expect(saveButton()).toHaveClass('ant-btn-block')
    type('Review queue', '6')
    fireEvent.click(saveButton())
    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByLabelText('Review queue')).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Edit limits' })).toBeInTheDocument()
  })

  it('shows the saved limits on the collapsed line even when the refetch after the save fails', async () => {
    viewport(375)
    let saved = false
    serve((path, method) => {
      if (path !== '/team/settings') return undefined
      if (method === 'PATCH') {
        saved = true
        return json(200, settings({ wip: { ...DEFAULTS, review_limit: 6 }, revision: 2 }))
      }
      return saved ? json(500, { detail: 'boom' }) : undefined
    })
    renderControl('lead')
    fireEvent.click(await screen.findByRole('button', { name: 'Edit limits' }))
    type('Review queue', '6')
    fireEvent.click(saveButton())
    expect(await screen.findByText('WIP limits saved.')).toBeInTheDocument()
    await waitFor(() => expect(settingsGets()).toBeGreaterThanOrEqual(2))
    expect(
      await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 6'),
    ).toBeInTheDocument()
  })

  it("opens the limit history from the member's line", async () => {
    const history = [
      {
        id: 1,
        field: 'wip_review_limit',
        old_value: 5,
        new_value: 7,
        changed_by: { id: 1, name: 'Andrew' },
        changed_at: '2026-11-08T11:02:00Z',
        subject_user: null,
      },
    ]
    serve(undefined, settings({ history }))
    renderControl('member')
    await screen.findByText('WIP limits: 1 per person (+1 when blocked) · review queue 5')
    fireEvent.click(screen.getByRole('button', { name: 'History' }))
    expect(await screen.findByText('Andrew changed review queue 5 → 7')).toBeInTheDocument()
  })

  it("puts History on the lead's card", async () => {
    serve()
    renderControl('lead')
    await screen.findByLabelText('Per person')
    const card = screen.getByText('WIP limits').closest('.ant-card') as HTMLElement
    fireEvent.click(within(card).getByRole('button', { name: 'History' }))
    expect(
      await screen.findByText('No changes yet. The limits are the server defaults.'),
    ).toBeInTheDocument()
  })
})
