import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ResendConfirmationButton } from './ResendConfirmationButton'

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

const EMAIL = 'ivan@example.com'
const RATE_LIMITED = 'Too many attempts. Wait a few minutes and try again.'

type Handler = () => Response | Promise<Response>

describe('ResendConfirmationButton', () => {
  const fetchMock = vi.fn()
  const calls: { method: string; path: string }[] = []
  let handler: Handler

  beforeEach(() => {
    fetchMock.mockReset()
    calls.length = 0
    handler = () => json(202, { message: 'sent' })
    fetchMock.mockImplementation(async (req: Request) => {
      const path = new URL(req.url).pathname.replace(/^\/api\/v1/, '')
      calls.push({ method: req.method, path })
      if (path === '/auth/verify-email/resend') return handler()
      return json(404, { code: 'not_found' })
    })
    vi.stubGlobal('fetch', fetchMock)
    // The resend is a normal signed-in call (Settings and the banner).
    setAccessToken(freshToken())
  })

  afterEach(() => {
    clearAccessToken()
    vi.unstubAllGlobals()
  })

  const renderButton = (props: Partial<Parameters<typeof ResendConfirmationButton>[0]> = {}) => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    render(
      <Provider store={store}>
        <App>
          <ResendConfirmationButton email={EMAIL} {...props} />
        </App>
      </Provider>,
    )
    return screen.getByRole('button', { name: /Resend confirmation/ })
  }

  it('is labelled Resend confirmation with the send icon, and takes size and type', () => {
    const button = renderButton({ size: 'small', type: 'link' })
    expect(button).toHaveTextContent('Resend confirmation')
    expect(button.querySelector('.anticon-send')).not.toBeNull()
    expect(button).toHaveClass('ant-btn-sm', 'ant-btn-link')
  })

  it('a press sends one POST, the button loads, then the 48-hour toast names the address', async () => {
    let release: (r: Response) => void = () => {}
    handler = () =>
      new Promise<Response>((resolve) => {
        release = resolve
      })
    const button = renderButton()
    fireEvent.click(button)
    fireEvent.click(button)

    await waitFor(() => expect(button).toHaveClass('ant-btn-loading'))
    fireEvent.click(button)
    release(json(202, { message: 'sent' }))

    expect(
      await screen.findByText(`Confirmation link sent to ${EMAIL}. It works for 48 hours.`),
    ).toBeInTheDocument()
    expect(calls.filter((c) => c.path === '/auth/verify-email/resend')).toEqual([
      { method: 'POST', path: '/auth/verify-email/resend' },
    ])
    await waitFor(() => expect(button).not.toHaveClass('ant-btn-loading'))
  })

  it('a rate limit toasts the shared line and the button can be pressed again', async () => {
    handler = () => json(429, { detail: 'Too many requests.', code: 'rate_limited' })
    const button = renderButton()
    fireEvent.click(button)
    expect(await screen.findByText(RATE_LIMITED)).toBeInTheDocument()
    expect(screen.queryByText(/Confirmation link sent/)).toBeNull()

    handler = () => json(202, { message: 'sent' })
    await waitFor(() => expect(button).not.toHaveClass('ant-btn-loading'))
    fireEvent.click(button)
    expect(
      await screen.findByText(`Confirmation link sent to ${EMAIL}. It works for 48 hours.`),
    ).toBeInTheDocument()
    expect(calls.filter((c) => c.path === '/auth/verify-email/resend')).toHaveLength(2)
  })

  it('an address confirmed meanwhile toasts that it is already confirmed', async () => {
    handler = () =>
      json(409, { detail: 'Email already verified.', code: 'email_already_verified' })
    fireEvent.click(renderButton())
    expect(await screen.findByText('Your email is already confirmed.')).toBeInTheDocument()
    expect(screen.queryByText(/Confirmation link sent/)).toBeNull()
  })
})
