import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { TakeButton } from './TakeButton'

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

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const TICKET = { id: 42, key: 'UL-42', title: 'Fix login' }

const ME = { id: 2, username: 'me', name: 'Me', role: 'member' } as unknown as User

const fetchMock = vi.fn()
const takes = () =>
  fetchMock.mock.calls.filter(([input]) => {
    const req = input as Request
    return req.method === 'POST' && new URL(req.url).pathname.endsWith('/tickets/UL-42/take')
  })

const renderButton = (onConflict?: () => unknown) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(ME))
  render(
    <Provider store={store}>
      <MemoryRouter>
        <App>
          <TakeButton ticket={TICKET} size="small" onConflict={onConflict} />
        </App>
      </MemoryRouter>
    </Provider>,
  )
}

const button = () => screen.getByRole('button', { name: 'Take UL-42: Fix login' })

describe('TakeButton', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('posts /tickets/UL-42/take and says the ticket is yours', async () => {
    fetchMock.mockResolvedValue(json(200, { id: 42, key: 'UL-42', assignees: [2] }))
    renderButton()
    expect(button()).toHaveTextContent('Take')
    fireEvent.click(button())
    expect(await screen.findByText('UL-42 is yours.')).toBeInTheDocument()
    expect(takes()).toHaveLength(1)
  })

  it('on already_taken refetches through onConflict first, then warns', async () => {
    fetchMock.mockResolvedValue(json(409, { detail: 'taken', code: 'already_taken' }))
    const warning = 'Someone else already took this ticket. Pick another one.'
    const seenBefore: boolean[] = []
    const onConflict = vi.fn(async () => {
      seenBefore.push(document.body.textContent?.includes(warning) ?? false)
    })
    renderButton(onConflict)
    fireEvent.click(button())
    expect(await screen.findByText(warning)).toBeInTheDocument()
    expect(onConflict).toHaveBeenCalledTimes(1)
    expect(seenBefore).toEqual([false])
  })

  it('on ticket_closed shows the closed copy', async () => {
    fetchMock.mockResolvedValue(json(409, { detail: 'closed', code: 'ticket_closed' }))
    renderButton()
    fireEvent.click(button())
    expect(await screen.findByText('This ticket is already closed.')).toBeInTheDocument()
  })

  it('maps any other error through the copy map', async () => {
    fetchMock.mockResolvedValue(json(404, { detail: 'gone', code: 'not_found' }))
    renderButton()
    fireEvent.click(button())
    expect(await screen.findByText("We couldn't find that. It may have been deleted.")).toBeInTheDocument()
  })

  it('ignores a second click while the first take is in flight', async () => {
    let release: (r: Response) => void = () => {}
    fetchMock.mockImplementation(
      () => new Promise<Response>((resolve) => (release = resolve)),
    )
    renderButton()
    fireEvent.click(button())
    fireEvent.click(button())
    fireEvent.click(button())
    await waitFor(() => expect(takes()).toHaveLength(1))
    await waitFor(() => expect(button()).toHaveClass('ant-btn-loading'))
    release(json(200, { id: 42, key: 'UL-42', assignees: [2] }))
    expect(await screen.findByText('UL-42 is yours.')).toBeInTheDocument()
    expect(takes()).toHaveLength(1)
  })

  it('a take that puts me over my limit says so in the same toast, after the success line', async () => {
    fetchMock.mockResolvedValue(
      json(200, {
        id: 42,
        key: 'UL-42',
        assignees: [2],
        wip_warnings: [{ kind: 'person', user_id: 2, name: 'Me', count: 2, limit: 1 }],
      }),
    )
    renderButton()
    fireEvent.click(button())
    const first = await screen.findByText('UL-42 is yours.')
    const toast = first.closest('.ant-message-notice') as HTMLElement
    expect(toast).toHaveClass('ant-message-notice-warning')
    expect(toast).toHaveTextContent(
      'WIP warning: you now have 2 tickets in progress (limit 1). Finish or move one before starting another.',
    )
    expect(document.querySelectorAll('.ant-message-notice')).toHaveLength(1)
    // The take is saved and nothing is disabled.
    expect(button()).toBeEnabled()
    expect(takes()).toHaveLength(1)
  })

  it('a take with no warnings shows the old success toast only', async () => {
    fetchMock.mockResolvedValue(json(200, { id: 42, key: 'UL-42', assignees: [2], wip_warnings: [] }))
    renderButton()
    fireEvent.click(button())
    const first = await screen.findByText('UL-42 is yours.')
    const toast = first.closest('.ant-message-notice') as HTMLElement
    expect(toast).toHaveClass('ant-message-notice-success')
    expect(toast).not.toHaveTextContent('WIP warning')
  })
})
