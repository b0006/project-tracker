import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { UserForm } from './UserForm'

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

const SECRET = 'SECRET-TEMP-PW-123'

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

// A JWT whose exp is far away, so the base query does not pre-refresh before the request.
const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const ORG = 'ulbi-project-group-12'
const INVITE_LABEL = `Send an invite to ${ORG} on GitHub`
const NO_TOKEN = 'Org invites need a GitHub token on the server. Invite them on GitHub instead.'

const created = (over: Record<string, unknown> = {}) => ({
  user: {
    id: 9,
    username: 'andrey',
    name: 'Andrey',
    role: 'member',
    is_active: true,
    must_change_password: true,
    avatar_color: null,
    github_login: 'ivan-dev',
    github_linked: false,
  },
  temporary_password: SECRET,
  ...over,
})

const status = (token_configured: boolean) => ({
  org: ORG,
  token_configured,
  webhook_configured: true,
  sweep_configured: true,
  unmapped_count: 0,
  last_delivery: null,
  queue: { pending: 0, failed: 0 },
  worker: { age_seconds: 1, last_tick_ok: true },
})

const urlOf = (input: unknown) => (input instanceof Request ? input.url : String(input))
const isStatus = (input: unknown) => urlOf(input).endsWith('/github/status')
const createCalls = (fetchMock: ReturnType<typeof vi.fn>) =>
  fetchMock.mock.calls.filter(([input]) => urlOf(input).endsWith('/users'))

// The real store and the real generated endpoint: no mocked hooks, so a no-op reset shows up.
const makeStore = () =>
  configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })

describe('UserForm against the real store', () => {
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

  it('the temporary password is shown once and is not left in the RTK mutation cache (CR-UI-01)', async () => {
    fetchMock.mockImplementation((input: unknown) =>
      Promise.resolve(isStatus(input) ? json(200, status(true)) : json(201, created())),
    )
    const store = makeStore()
    render(
      <Provider store={store}>
        <App>
          <UserForm open onClose={() => {}} />
        </App>
      </Provider>,
    )
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
    fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
    expect(screen.getByLabelText('Temporary password')).toHaveTextContent(SECRET)
    expect(createCalls(fetchMock)).toHaveLength(1)
    // The component still holds the secret for the reveal; the store must not.
    await waitFor(() => expect(JSON.stringify(store.getState())).not.toContain(SECRET))
    expect(Object.keys(store.getState().api.mutations)).toHaveLength(0)
  })

  it('while the create request is in flight the modal cannot be closed, so the reveal is not lost (WR-UI-04)', async () => {
    let respond: (r: Response) => void = () => {}
    fetchMock.mockImplementation((input: unknown) =>
      isStatus(input)
        ? Promise.resolve(json(200, status(true)))
        : new Promise<Response>((resolve) => (respond = resolve)),
    )
    const onClose = vi.fn()
    render(
      <Provider store={makeStore()}>
        <App>
          <UserForm open onClose={onClose} />
        </App>
      </Provider>,
    )
    const dialog = screen.getByRole('dialog')
    expect(document.querySelector('.ant-modal-close')).not.toBeNull()
    fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
    fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    await waitFor(() => expect(within(dialog).getByRole('button', { name: 'Cancel' })).toBeDisabled())
    expect(document.querySelector('.ant-modal-close')).toBeNull()
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(onClose).not.toHaveBeenCalled()

    respond(
      json(201, {
        user: { id: 9, username: 'andrey', name: 'Andrey', role: 'member', is_active: true, must_change_password: true, avatar_color: null },
        temporary_password: SECRET,
      }),
    )
    expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
  })

  it('a double submit (during validation and during the request) creates one account', async () => {
    let respond: (r: Response) => void = () => {}
    fetchMock.mockImplementation((input: unknown) =>
      isStatus(input)
        ? Promise.resolve(json(200, status(true)))
        : new Promise<Response>((resolve) => (respond = resolve)),
    )
    render(
      <Provider store={makeStore()}>
        <App>
          <UserForm open onClose={() => {}} />
        </App>
      </Provider>,
    )
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
    fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
    const create = within(dialog).getByRole('button', { name: 'Create account' })
    fireEvent.click(create)
    fireEvent.click(create)
    await waitFor(() => expect(createCalls(fetchMock)).toHaveLength(1))
    fireEvent.click(create)
    await new Promise((r) => setTimeout(r, 30))
    expect(createCalls(fetchMock)).toHaveLength(1)

    respond(json(201, created()))
    expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
    expect(createCalls(fetchMock)).toHaveLength(1)
  })

  describe('GitHub handle and org invite (U15-U17)', () => {
    const renderForm = (statusResponse: () => Promise<Response>, createResponse = created()) => {
      fetchMock.mockImplementation((input: unknown) =>
        isStatus(input) ? statusResponse() : Promise.resolve(json(201, createResponse)),
      )
      render(
        <Provider store={makeStore()}>
          <App>
            <UserForm open onClose={() => {}} />
          </App>
        </Provider>,
      )
      return screen.getByRole('dialog')
    }

    const fill = (dialog: HTMLElement, handle: string) => {
      fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
      fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
      fireEvent.change(within(dialog).getByLabelText('GitHub handle (optional)'), {
        target: { value: handle },
      })
    }

    const submit = (dialog: HTMLElement) =>
      fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    const sentBody = async () => {
      const [input] = createCalls(fetchMock)[0]
      return JSON.parse(await (input as Request).clone().text()) as Record<string, unknown>
    }

    it('the handle field sits after Display name with its extra text', () => {
      const dialog = renderForm(() => Promise.resolve(json(200, status(true))))
      const labels = Array.from(dialog.querySelectorAll('.ant-form-item-label label')).map(
        (l) => l.textContent,
      )
      // Email and Telegram (05.1-15) sit between Display name and the handle.
      expect(labels.indexOf('GitHub handle (optional)')).toBe(labels.indexOf('Display name') + 3)
      expect(
        within(dialog).getByText(
          'Their GitHub username. Tickets move when they push or open PRs either way; with the handle, the work is credited to them. A leading @ is fine.',
        ),
      ).toBeInTheDocument()
      expect(within(dialog).getByPlaceholderText('ivan-dev')).toBeInTheDocument()
    })

    it('while the status loads neither the checkbox nor the no-token line shows', async () => {
      const dialog = renderForm(() => new Promise<Response>(() => {}))
      fill(dialog, 'ivan-dev')
      await waitFor(() => expect(fetchMock).toHaveBeenCalled())
      expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument()
      expect(within(dialog).queryByText(NO_TOKEN)).not.toBeInTheDocument()
    })

    it('without a token the no-token line shows and no send_invite is sent', async () => {
      const dialog = renderForm(() => Promise.resolve(json(200, status(false))))
      fill(dialog, '@ivan-dev ')
      expect(await within(dialog).findByText(NO_TOKEN)).toBeInTheDocument()
      expect(within(dialog).queryByLabelText(INVITE_LABEL)).not.toBeInTheDocument()
      submit(dialog)
      expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
      const body = await sentBody()
      expect(body.github_login).toBe('ivan-dev')
      expect(body).not.toHaveProperty('send_invite')
    })

    it('a ticked invite is sent and its outcome sits above the temporary password', async () => {
      const dialog = renderForm(
        () => Promise.resolve(json(200, status(true))),
        created({ invite: { status: 'invited', reason: null } }),
      )
      fill(dialog, 'ivan-dev')
      const box = await within(dialog).findByLabelText(INVITE_LABEL)
      expect(box).not.toBeChecked()
      fireEvent.click(box)
      submit(dialog)

      const alert = await screen.findByText(
        `Handle saved. An invite to ${ORG} is on its way to @ivan-dev.`,
      )
      expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-success')
      const password = screen.getByLabelText('Temporary password')
      expect(alert.compareDocumentPosition(password) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(await sentBody()).toMatchObject({ github_login: 'ivan-dev', send_invite: true })
    })

    it('a failed invite still reveals the account, with the warning Alert', async () => {
      const dialog = renderForm(
        () => Promise.resolve(json(200, status(true))),
        created({ invite: { status: 'failed', reason: 'forbidden' } }),
      )
      fill(dialog, 'ivan-dev')
      fireEvent.click(await within(dialog).findByLabelText(INVITE_LABEL))
      submit(dialog)
      const alert = await screen.findByText(
        "Handle saved, but the invite didn't go through: the server's GitHub token isn't allowed to send org invites. You can invite them on GitHub instead.",
      )
      expect(alert.closest('.ant-alert')).toHaveClass('ant-alert-warning')
      expect(screen.getByLabelText('Temporary password')).toHaveTextContent(SECRET)
    })

    it('no handle sends neither field and shows no invite Alert', async () => {
      const dialog = renderForm(() => Promise.resolve(json(200, status(true))))
      fill(dialog, '')
      submit(dialog)
      expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
      const body = await sentBody()
      expect(body).not.toHaveProperty('github_login')
      expect(body).not.toHaveProperty('send_invite')
      // The reveal's own Alert is the password warning; there is no invite outcome.
      expect(screen.queryByText(/Handle saved/)).not.toBeInTheDocument()
    })

    it('an invalid handle is refused on the client', async () => {
      const dialog = renderForm(() => Promise.resolve(json(200, status(true))))
      fill(dialog, 'a_b')
      submit(dialog)
      expect(
        await within(dialog).findByText(
          'GitHub handles use letters, numbers and single dashes, up to 39 characters.',
        ),
      ).toBeInTheDocument()
      expect(createCalls(fetchMock)).toHaveLength(0)
    })

    it('a server github_login_taken lands under the handle field', async () => {
      fetchMock.mockImplementation((input: unknown) =>
        Promise.resolve(
          isStatus(input)
            ? json(200, status(true))
            : json(409, { detail: 'raw', code: 'github_login_taken' }),
        ),
      )
      render(
        <Provider store={makeStore()}>
          <App>
            <UserForm open onClose={() => {}} />
          </App>
        </Provider>,
      )
      const dialog = screen.getByRole('dialog')
      fill(dialog, 'ivan-dev')
      submit(dialog)
      expect(
        await within(dialog).findByText('Another account already has this GitHub handle.'),
      ).toBeInTheDocument()
      expect(screen.queryByText('Account created for Andrey')).not.toBeInTheDocument()
    })
  })

  describe('Email and Telegram (D-02)', () => {
    const EMAIL_EXTRA =
      "They can sign in with it and get sign-in links. It's saved as unconfirmed, and no email is sent now."
    const TELEGRAM_EXTRA = 'Their Telegram username. A leading @ is fine.'

    const renderForm = (createResponse: () => Response = () => json(201, created())) => {
      fetchMock.mockImplementation((input: unknown) =>
        Promise.resolve(isStatus(input) ? json(200, status(true)) : createResponse()),
      )
      render(
        <Provider store={makeStore()}>
          <App>
            <UserForm open onClose={() => {}} />
          </App>
        </Provider>,
      )
      return screen.getByRole('dialog')
    }

    const fill = (dialog: HTMLElement, email: string, telegram: string) => {
      fireEvent.change(within(dialog).getByLabelText('Username'), { target: { value: 'andrey' } })
      fireEvent.change(within(dialog).getByLabelText('Display name'), { target: { value: 'Andrey' } })
      fireEvent.change(within(dialog).getByLabelText('Email (optional)'), { target: { value: email } })
      fireEvent.change(within(dialog).getByLabelText('Telegram (optional)'), {
        target: { value: telegram },
      })
    }

    const submit = (dialog: HTMLElement) =>
      fireEvent.click(within(dialog).getByRole('button', { name: 'Create account' }))

    const sentBody = async () => {
      const [input] = createCalls(fetchMock)[0]
      return JSON.parse(await (input as Request).clone().text()) as Record<string, unknown>
    }

    it('Email and Telegram follow Display name, before the GitHub handle, with their extras', () => {
      const dialog = renderForm()
      const labels = Array.from(dialog.querySelectorAll('.ant-form-item-label label')).map(
        (l) => l.textContent,
      )
      const name = labels.indexOf('Display name')
      expect(labels.slice(name + 1, name + 4)).toEqual([
        'Email (optional)',
        'Telegram (optional)',
        'GitHub handle (optional)',
      ])
      expect(within(dialog).getByText(EMAIL_EXTRA)).toBeInTheDocument()
      expect(within(dialog).getByText(TELEGRAM_EXTRA)).toBeInTheDocument()
    })

    it('sends the trimmed email and the handle without its @', async () => {
      const dialog = renderForm()
      fill(dialog, ' andrey@example.com ', ' @andrey_dev ')
      submit(dialog)
      expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
      const body = await sentBody()
      expect(body.email).toBe('andrey@example.com')
      expect(body.telegram_handle).toBe('andrey_dev')
    })

    it('leaves both out of the request when they are empty', async () => {
      const dialog = renderForm()
      fill(dialog, '  ', '')
      submit(dialog)
      expect(await screen.findByText('Account created for Andrey')).toBeInTheDocument()
      const body = await sentBody()
      expect(body).not.toHaveProperty('email')
      expect(body).not.toHaveProperty('telegram_handle')
    })

    it.each([
      ['not-an-email', 'andrey_dev', 'Enter a valid email address, like ivan@example.com.'],
      ['', '@abc', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
      ['', 'bad-handle', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ])('refuses email %j / Telegram %j on the client', async (email, telegram, copy) => {
      const dialog = renderForm()
      fill(dialog, email, telegram)
      submit(dialog)
      expect(await within(dialog).findByText(copy)).toBeInTheDocument()
      expect(createCalls(fetchMock)).toHaveLength(0)
    })

    it.each([
      ['email_taken', 409, 'Email (optional)', 'Another account already uses this email.'],
      ['email_invalid', 422, 'Email (optional)', 'Enter a valid email address, like ivan@example.com.'],
      ['telegram_taken', 409, 'Telegram (optional)', 'Another account already uses this Telegram username.'],
      ['telegram_invalid', 422, 'Telegram (optional)', 'Telegram usernames use 5–32 letters, numbers or underscores.'],
    ])('a server %s lands under its field', async (code, httpStatus, label, copy) => {
      const dialog = renderForm(() => json(httpStatus, { detail: 'raw', code }))
      fill(dialog, 'andrey@example.com', 'andrey_dev')
      submit(dialog)
      const message = await within(dialog).findByText(copy)
      const item = within(dialog).getByLabelText(label).closest('.ant-form-item') as HTMLElement
      expect(item).toContainElement(message)
      expect(screen.queryByText('Account created for Andrey')).not.toBeInTheDocument()
    })
  })
})
