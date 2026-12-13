import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { useState } from 'react'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { MarkdownEditor } from './MarkdownEditor'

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

// rc-mentions and Typography measure themselves; jsdom has no ResizeObserver and no
// pseudo-element getComputedStyle.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver
const realGetComputedStyle = window.getComputedStyle
window.getComputedStyle = ((el: Element) => realGetComputedStyle(el)) as typeof getComputedStyle

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const person = (id: number, username: string, name: string, isActive = true) => ({
  id,
  username,
  name,
  role: 'member',
  is_active: isActive,
  must_change_password: false,
  avatar_color: null,
})

const ME = person(1, 'lena', 'Lena')
const USERS = [
  ME,
  person(2, 'olivia', 'Olivia'), // "@iv" matches inside the username
  person(3, 'ivan', 'Ivan Petrov'),
  person(4, 'kate', 'Kate Ivleva'), // "@iv" matches the name only
  person(5, 'ivor', 'Ivor Gone', false), // inactive: never offered
]

let usersResponse: () => Promise<Response> = async () => json(USERS)
const uploads: string[] = []

beforeEach(() => {
  usersResponse = async () => json(USERS)
  uploads.length = 0
  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: unknown) => {
      const req = input as Request
      const path = new URL(req.url).pathname
      if (path.endsWith('/users')) return usersResponse()
      if (path.endsWith('/attachments')) {
        uploads.push(path)
        return json({ id: 9, filename: 'shot.png', mime_type: 'image/png', url: '/a/9' }, 201)
      }
      return json([])
    }),
  )
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAccessToken()
})

const Harness = ({
  mentions,
  onSubmit,
  initial = '',
}: {
  mentions?: boolean
  onSubmit?: () => void
  initial?: string
}) => {
  const [value, setValue] = useState(initial)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit?.()
      }}
    >
      <MarkdownEditor value={value} onChange={setValue} ticketId={42} mentions={mentions} />
      <output data-testid="value">{value}</output>
    </form>
  )
}

const renderEditor = (props: Parameters<typeof Harness>[0] = {}) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(ME as unknown as User))
  const utils = render(
    <Provider store={store}>
      <App>
        <Harness {...props} />
      </App>
    </Provider>,
  )
  return { ...utils, textarea: screen.getByRole('textbox') as HTMLTextAreaElement }
}

const type = (ta: HTMLTextAreaElement, text: string) => {
  fireEvent.change(ta, { target: { value: text } })
  ta.setSelectionRange(text.length, text.length)
  fireEvent.keyUp(ta, { key: text.slice(-1), which: text.charCodeAt(text.length - 1) })
}

const KEY = { ArrowDown: 40, Enter: 13 } as const
const press = (ta: HTMLTextAreaElement, key: keyof typeof KEY) => {
  fireEvent.keyDown(ta, { key, which: KEY[key], keyCode: KEY[key] })
  fireEvent.keyUp(ta, { key, which: KEY[key], keyCode: KEY[key] })
}

const popupOptions = () =>
  Array.from(document.querySelectorAll('.ant-mentions-dropdown-menu-item')).map(
    (el) => el.textContent,
  )

describe('MarkdownEditor mentions', () => {
  it('lists active teammates except me on @', async () => {
    const { textarea } = renderEditor({ mentions: true })
    // Wait for the users query before typing.
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    await act(async () => {})
    type(textarea, '@')
    await waitFor(() => expect(popupOptions().length).toBe(3))
    const rows = popupOptions()
    expect(rows).toEqual(['OOlivia@olivia', 'IIvan Petrov@ivan', 'KKate Ivleva@kate'])
    expect(rows.join()).not.toContain('@lena')
    expect(rows.join()).not.toContain('@ivor')
  })

  it('filters on username or name, case-insensitively', async () => {
    const { textarea } = renderEditor({ mentions: true })
    await act(async () => {})
    type(textarea, '@IV')
    await waitFor(() => expect(popupOptions()).toHaveLength(3))
    type(textarea, '@petr')
    await waitFor(() => expect(popupOptions()).toEqual(['IIvan Petrov@ivan']))
  })

  it('@iv, ArrowDown, Enter inserts "@ivan " and does not submit', async () => {
    const onSubmit = vi.fn()
    const { textarea } = renderEditor({ mentions: true, onSubmit })
    await act(async () => {})
    type(textarea, '@iv')
    await waitFor(() => expect(popupOptions()[0]).toContain('@olivia'))
    press(textarea, 'ArrowDown')
    press(textarea, 'Enter')
    await waitFor(() => expect(screen.getByTestId('value').textContent).toBe('@ivan '))
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('says no teammate matches the query', async () => {
    const { textarea } = renderEditor({ mentions: true })
    await act(async () => {})
    // Typed key by key, as a person would: the popup opens on "@" and stays open while it narrows.
    type(textarea, '@')
    type(textarea, '@z')
    type(textarea, '@zz')
    expect(await screen.findByText('No teammate matches “zz”.')).toBeInTheDocument()
  })

  it("shows AntD's spinner while users load", async () => {
    usersResponse = () => new Promise<Response>(() => {})
    const { textarea } = renderEditor({ mentions: true })
    type(textarea, '@')
    await waitFor(() =>
      expect(document.querySelector('.ant-mentions-dropdown .ant-spin')).not.toBeNull(),
    )
  })

  it('still uploads a pasted screenshot and inserts the link at the caret', async () => {
    const { textarea } = renderEditor({ mentions: true, initial: 'see ' })
    textarea.setSelectionRange(4, 4)
    const file = new File(['x'], 'shot.png', { type: 'image/png' })
    fireEvent.paste(textarea, {
      clipboardData: { items: [{ kind: 'file', getAsFile: () => file }] },
    })
    await waitFor(() =>
      expect(screen.getByTestId('value').textContent).toBe('see \n\n![shot.png](/a/9)\n'),
    )
    expect(uploads).toHaveLength(1)
    expect(screen.getByRole('button', { name: /Attach file/ })).toBeEnabled()
  })

  it('without the prop renders the plain textarea and never loads users', async () => {
    renderEditor()
    expect(document.querySelector('.ant-mentions')).toBeNull()
    expect(screen.getByPlaceholderText('Write in markdown…')).toBeInTheDocument()
    await act(async () => {})
    const paths = vi
      .mocked(fetch)
      .mock.calls.map(([input]) => new URL((input as Request).url).pathname)
    expect(paths.some((p) => p.endsWith('/users'))).toBe(false)
  })
})

const renderPlain = (attachments?: boolean) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(setUser(ME as unknown as User))
  const Plain = () => {
    const [value, setValue] = useState('see ')
    return (
      <>
        <MarkdownEditor value={value} onChange={setValue} attachments={attachments} />
        <output data-testid="value">{value}</output>
      </>
    )
  }
  render(
    <Provider store={store}>
      <App>
        <Plain />
      </App>
    </Provider>,
  )
  return screen.getByRole('textbox') as HTMLTextAreaElement
}

describe('MarkdownEditor attachments', () => {
  it('shows the Attach file row by default', () => {
    renderPlain()
    expect(screen.getByRole('button', { name: /Attach file/ })).toBeInTheDocument()
    expect(screen.getByText(/Paste a screenshot to upload inline/)).toBeInTheDocument()
  })

  it('a pasted file without a ticket still warns by default (ticket editors unchanged)', async () => {
    const textarea = renderPlain()
    const file = new File(['x'], 'shot.png', { type: 'image/png' })
    fireEvent.paste(textarea, {
      clipboardData: { items: [{ kind: 'file', getAsFile: () => file }] },
    })
    expect(
      await screen.findByText('Save the ticket/comment first, then paste attachments.'),
    ).toBeInTheDocument()
  })

  it('attachments={false} hides the row and ignores pasted and dropped files', async () => {
    const textarea = renderPlain(false)
    expect(screen.queryByRole('button', { name: /Attach file/ })).toBeNull()
    expect(screen.queryByText(/Paste a screenshot to upload inline/)).toBeNull()
    expect(document.querySelector('input[type="file"]')).toBeNull()
    const file = new File(['x'], 'shot.png', { type: 'image/png' })
    fireEvent.paste(textarea, {
      clipboardData: { items: [{ kind: 'file', getAsFile: () => file }] },
    })
    const drop = new Event('drop', { bubbles: true, cancelable: true })
    Object.defineProperty(drop, 'dataTransfer', { value: { files: [file] } })
    textarea.dispatchEvent(drop)
    expect(drop.defaultPrevented).toBe(true)
    await act(async () => {})
    expect(screen.queryByText(/Save the ticket\/comment first/)).toBeNull()
    expect(uploads).toHaveLength(0)
    expect(screen.getByTestId('value').textContent).toBe('see ')
  })
})
