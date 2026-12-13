import { configureStore } from '@reduxjs/toolkit'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ReportStatusTag, reportStatusCopy, type Report } from '@/entities/Report'
import { authReducer } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { ReportEditor } from './ReportEditor'

// The report copy is language-aware; these tests assert the English wording.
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

const HINT = 'Опишите своими словами, что мешало. Если сложностей нет — напишите «Нет».'

const report = (over: Partial<Report> = {}): Report => ({
  id: 7,
  cycle: { key: '2026-W46', first_day: '2026-11-09', last_day: '2026-11-13' },
  week: 'current',
  editable: true,
  status: 'draft',
  done: '- UL-3 Login page\n- UL-9 Ghost ticket',
  planned: '- UL-5 Signup form',
  problems: 'Нет',
  revision: 1,
  problems_hint: HINT,
  blocked_hints: [],
  github_hints: [],
  generated_at: '2026-11-13T10:00:00Z',
  updated_at: '2026-11-13T10:00:00Z',
  submitted_at: null,
  latest_submission: null,
  ...over,
})

const PREVIEW = {
  applied: false,
  rendered_text: 'Лена\nЧто сделано:\n- UL-3 Login page',
  ticket_refs: [],
  version: null,
  revision: 1,
  submitted_at: null,
}

type Handler = (
  path: string,
  init: { method: string; body: Record<string, unknown> | undefined; search: string },
) => Response | Promise<Response> | undefined

const fetchMock = vi.fn()
const requests: { method: string; path: string; search: string; body: unknown }[] = []

const serve = (handler: Handler) => {
  fetchMock.mockImplementation(async (input: unknown) => {
    const req = input as Request
    const url = new URL(req.url)
    const method = req.method
    const text = method === 'GET' ? '' : await req.clone().text()
    const body = text ? JSON.parse(text) : undefined
    const path = url.pathname.replace(/^\/api\/v1/, '')
    requests.push({ method, path, search: url.search, body })
    const res = await handler(path, { method, body, search: url.search })
    if (res) return res
    if (method === 'PUT' && path === '/reports/7') {
      return json(200, report({ ...(body as Partial<Report>), revision: (body!.revision as number) + 1 }))
    }
    if (method === 'POST' && path === '/reports/7/submit') return json(200, PREVIEW)
    return json(404, { detail: 'nope', code: 'not_found' })
  })
}

const puts = () => requests.filter((r) => r.method === 'PUT' && r.path === '/reports/7')
const submits = () => requests.filter((r) => r.method === 'POST' && r.path === '/reports/7/submit')
const regenerates = () =>
  requests.filter((r) => r.method === 'POST' && r.path === '/reports/7/regenerate')

const renderEditor = (r: Report = report(), onReadOnly = vi.fn()) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  // `rerender` with `editor={false}` unmounts only the editor; the App (and its toasts) stay.
  const tree = (editor = true) => (
    <Provider store={store}>
      <MemoryRouter>
        <App>{editor && <ReportEditor report={r} cycle="current" onReadOnly={onReadOnly} />}</App>
      </MemoryRouter>
    </Provider>
  )
  const { rerender } = render(tree())
  return { onReadOnly, unmountEditor: () => rerender(tree(false)) }
}

const section = (name: string) => screen.getByRole('textbox', { name }) as HTMLTextAreaElement
// AntD puts the status class on the TextArea's count wrapper.
const hasErrorStatus = (el: HTMLElement) => !!el.closest('.ant-input-status-error')

const openDialogs = () =>
  screen.queryAllByRole('dialog').filter((d) => !d.className.includes('-leave'))

const stubClipboard = (writeText: (text: string) => Promise<void>) => {
  Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
}

const typeInto = (name: string, value: string) => fireEvent.change(section(name), { target: { value } })

const beforeUnloadPrevented = () => {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

beforeEach(() => {
  fetchMock.mockReset()
  requests.length = 0
  vi.stubGlobal('fetch', fetchMock)
  setAccessToken(freshToken())
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  clearAccessToken()
  Reflect.deleteProperty(navigator, 'clipboard')
})

const useFakeTimers = () =>
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['setTimeout', 'clearTimeout'] })

describe('EditReport: submit validation errors show in the editor', () => {
  it('unknown_ticket_keys lists the keys and marks only the sections that hold them', async () => {
    serve((path) =>
      path === '/reports/7/submit'
        ? json(422, { detail: 'raw server detail', code: 'unknown_ticket_keys', keys: ['UL-9'] })
        : undefined,
    )
    renderEditor()

    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      "Some ticket keys in your report don't exist. Fix or remove them, then submit again.",
    )
    expect(within(alert).getByText('UL-9').tagName).toBe('CODE')
    expect(screen.queryByText('raw server detail')).not.toBeInTheDocument()
    expect(hasErrorStatus(section('Что сделано'))).toBe(true)
    expect(hasErrorStatus(section('Что планируем'))).toBe(false)
    expect(hasErrorStatus(section('Сложности'))).toBe(false)
    expect(openDialogs()).toHaveLength(0)
  })

  it('problems_required shows the field error under «Сложности» and focuses it', async () => {
    serve((path) =>
      path === '/reports/7/submit'
        ? json(422, { detail: 'x', code: 'problems_required' })
        : undefined,
    )
    renderEditor(report({ problems: '' }))

    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    expect(
      await screen.findByText(
        'Write a few words about what got in the way. If nothing did, write «Нет».',
      ),
    ).toBeInTheDocument()
    await waitFor(() => expect(document.activeElement).toBe(section('Сложности')))
    expect(hasErrorStatus(section('Сложности'))).toBe(true)
    expect(openDialogs()).toHaveLength(0)
  })

  it('report_too_long shows the alert; a 4,500-character paste is kept whole with a red counter', async () => {
    serve((path) =>
      path === '/reports/7/submit' ? json(422, { detail: 'x', code: 'report_too_long' }) : undefined,
    )
    renderEditor()

    const long = 'а'.repeat(4500)
    typeInto('Что сделано', long)
    expect(section('Что сделано').value).toHaveLength(4500)
    expect(screen.getByText('4,500 / 4,000')).toBeInTheDocument()
    expect(section('Что сделано').closest('[class*="out-of-range"]')).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    expect(
      await screen.findByText(
        'Your report is too long. Each section can have up to 4,000 characters and the whole report up to 10,000.',
      ),
    ).toBeInTheDocument()
    // The paste was sent whole: nothing was truncated on the way.
    expect((puts()[0].body as { done: string }).done).toHaveLength(4500)
    expect(section('Что сделано').value).toHaveLength(4500)
  })

  it('shows the total line only past 9,000 characters', async () => {
    serve(() => undefined)
    renderEditor()
    expect(screen.queryByText(/^Total /)).not.toBeInTheDocument()
    typeInto('Что сделано', 'а'.repeat(4000))
    typeInto('Что планируем', 'б'.repeat(4000))
    typeInto('Сложности', 'в'.repeat(1500))
    expect(screen.getByText('Total 9,500 / 10,000')).toBeInTheDocument()
  })
})

describe('EditReport: conflicts and failed saves never lose text', () => {
  it('stale_draft pauses autosave, offers Copy my text, and Reload draft takes the server copy', async () => {
    useFakeTimers()
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    serve((path, { method }) => {
      if (method === 'PUT') return json(409, { detail: 'x', code: 'stale_draft' })
      if (path === '/reports/me') {
        return json(200, report({ done: '- UL-3 From MCP', problems: '', revision: 5 }))
      }
      return undefined
    })
    renderEditor()

    typeInto('Что сделано', '- UL-3 Mine')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(
      'This draft changed somewhere else, for example in another tab or your AI client. Reload it to get the latest version.',
    )
    expect(puts()).toHaveLength(1)

    // Saving is paused: more typing sends nothing, and the text stays.
    typeInto('Что сделано', '- UL-3 Mine, edited')
    await act(() => vi.advanceTimersByTimeAsync(3000))
    expect(puts()).toHaveLength(1)
    expect(section('Что сделано').value).toBe('- UL-3 Mine, edited')

    fireEvent.click(within(alert).getByRole('button', { name: 'Copy my text' }))
    expect(await screen.findByText('Your text copied.')).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith(
      'Что сделано\n- UL-3 Mine, edited\n\nЧто планируем\n- UL-5 Signup form\n\nСложности\nНет',
    )

    fireEvent.click(within(alert).getByRole('button', { name: 'Reload draft' }))
    await waitFor(() => expect(section('Что сделано').value).toBe('- UL-3 From MCP'))
    expect(requests.find((r) => r.path === '/reports/me')?.search).toBe('?cycle=current')
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())

    serve(() => undefined)
    typeInto('Сложности', 'Нет')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: '- UL-3 From MCP', problems: 'Нет', revision: 5 })
  })

  it('stale_draft on submit pauses autosave the same way', async () => {
    serve((path) =>
      path === '/reports/7/submit' ? json(409, { detail: 'x', code: 'stale_draft' }) : undefined,
    )
    renderEditor()
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    expect(await screen.findByRole('button', { name: 'Reload draft' })).toBeInTheDocument()
    expect(openDialogs()).toHaveLength(0)
  })

  it('a network failure keeps the text, says so, retries on the next keystroke and guards unload', async () => {
    useFakeTimers()
    let fail = true
    serve((_path, { method }) => {
      if (method === 'PUT' && fail) throw new TypeError('Failed to fetch')
      return undefined
    })
    renderEditor()
    expect(beforeUnloadPrevented()).toBe(false)

    typeInto('Что сделано', '- UL-3 Offline edit')
    // A pending save already guards the tab.
    expect(beforeUnloadPrevented()).toBe(true)
    await act(() => vi.advanceTimersByTimeAsync(1600))
    expect(
      await screen.findByText(
        "Couldn't save. Your text is still here; we'll try again when you type.",
      ),
    ).toBeInTheDocument()
    expect(section('Что сделано').value).toBe('- UL-3 Offline edit')
    expect(beforeUnloadPrevented()).toBe(true)

    fail = false
    typeInto('Что сделано', '- UL-3 Offline edit!')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: '- UL-3 Offline edit!', revision: 1 })
    expect(await screen.findByText(/^Saved /)).toBeInTheDocument()
    expect(beforeUnloadPrevented()).toBe(false)
  })

  it('one save in flight: edits during a save trigger exactly one follow-up with the new revision', async () => {
    useFakeTimers()
    let release: (() => void) | null = null
    serve((path, { method, body }) => {
      if (method === 'PUT' && puts().length === 1) {
        return new Promise<Response>((resolve) => {
          release = () => resolve(json(200, report({ ...(body as Partial<Report>), revision: 2 })))
        })
      }
      return undefined
    })
    renderEditor()

    typeInto('Что сделано', 'one')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    await waitFor(() => expect(release).not.toBeNull())
    typeInto('Что сделано', 'one two')
    fireEvent.blur(section('Что сделано'))
    typeInto('Что сделано', 'one two three')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    expect(puts()).toHaveLength(1)

    await act(async () => release!())
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: 'one two three', revision: 2 })
    await act(() => vi.advanceTimersByTimeAsync(2000))
    expect(puts()).toHaveLength(2)
  })

  it('cycle_read_only on a save shows the existing toast and asks the page to refetch', async () => {
    serve((_path, { method }) =>
      method === 'PUT' ? json(409, { detail: 'x', code: 'cycle_read_only' }) : undefined,
    )
    const { onReadOnly } = renderEditor()
    typeInto('Что сделано', 'late')
    fireEvent.blur(section('Что сделано'))
    expect(await screen.findByText("Past cycles can't be changed.")).toBeInTheDocument()
    expect(onReadOnly).toHaveBeenCalled()
  })
})

describe('EditReport: the submit flow uses the text on screen (UI1-CR-02)', () => {
  const APPLIED = {
    applied: true,
    rendered_text: 'x',
    ticket_refs: [],
    version: 1,
    revision: 9,
    submitted_at: '2026-11-13T13:25:00Z',
  }
  const submitInDialog = () =>
    within(openDialogs()[0])
      .getAllByRole('button')
      .find((b) => b.textContent === 'Submit report')!

  it('typing during the flush is refused; preview and confirm send exactly what the textareas show', async () => {
    let release: (() => void) | null = null
    serve((_path, { method, body }) => {
      if (method === 'PUT' && puts().length === 1) {
        return new Promise<Response>((resolve) => {
          release = () => resolve(json(200, report({ ...(body as Partial<Report>), revision: 2 })))
        })
      }
      if (method === 'POST' && (body as { confirm?: boolean })?.confirm) return json(200, APPLIED)
      return undefined
    })
    renderEditor()
    typeInto('Сложности', 'Мешал CI')
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    await waitFor(() => expect(release).not.toBeNull())

    // The flush is on the wire: the textareas are read-only and a change is not taken.
    for (const name of ['Что сделано', 'Что планируем', 'Сложности']) {
      expect(section(name)).toHaveAttribute('readonly')
    }
    typeInto('Что сделано', 'late words')
    await act(async () => release!())
    await waitFor(() => expect(openDialogs()).toHaveLength(1))

    const shown = {
      done: section('Что сделано').value,
      planned: section('Что планируем').value,
      problems: section('Сложности').value,
    }
    expect(shown.problems).toBe('Мешал CI')
    expect(puts()).toHaveLength(1)
    expect(submits()[0].body).toEqual({ ...shown, revision: 2, confirm: false })

    fireEvent.click(submitInDialog())
    expect(await screen.findByText('Report submitted for 2026-W46.')).toBeInTheDocument()
    expect(submits()[1].body).toEqual({ ...shown, revision: 2, confirm: true })

    // Editing again: the textareas are writable and the next save carries the submit's revision.
    expect(section('Что сделано')).not.toHaveAttribute('readonly')
    typeInto('Что сделано', 'after submit')
    fireEvent.blur(section('Что сделано'))
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: 'after submit', problems: 'Мешал CI', revision: 9 })
  })

  it('while the preview is open autosave is paused; Back to editing resumes it', async () => {
    useFakeTimers()
    serve(() => undefined)
    renderEditor()
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))

    expect(section('Что сделано')).toHaveAttribute('readonly')
    typeInto('Что сделано', 'typed under the modal')
    await act(() => vi.advanceTimersByTimeAsync(3000))
    expect(puts()).toHaveLength(0)
    expect(section('Что сделано').value).toBe('- UL-3 Login page\n- UL-9 Ghost ticket')

    fireEvent.click(within(openDialogs()[0]).getByRole('button', { name: 'Back to editing' }))
    await waitFor(() => expect(section('Что сделано')).not.toHaveAttribute('readonly'))
    typeInto('Что сделано', 'back to it')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).toMatchObject({ done: 'back to it', revision: 1 })
  })

  // R2-WR-03: a rebuild inside the submit flow would bump the revision under the confirm.
  it('Regenerate is disabled while the submit flow runs', async () => {
    serve(() => undefined)
    renderEditor()
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    expect(screen.getByRole('button', { name: /Regenerate from activity/ })).toBeDisabled()
    fireEvent.click(within(openDialogs()[0]).getByRole('button', { name: 'Back to editing' }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Regenerate from activity/ })).toBeEnabled())
  })

  it('a preview error ends the flow and the textareas are writable again', async () => {
    serve((path) =>
      path === '/reports/7/submit' ? json(422, { detail: 'x', code: 'report_too_long' }) : undefined,
    )
    renderEditor()
    fireEvent.click(screen.getByRole('button', { name: /Submit report/ }))
    expect(await screen.findByText(/Your report is too long/)).toBeInTheDocument()
    expect(section('Что сделано')).not.toHaveAttribute('readonly')
  })
})

describe('EditReport: leaving the editor (UI1-WR-01)', () => {
  it('unmounting during a save waits for it: one save in flight, the follow-up carries the new revision', async () => {
    useFakeTimers()
    let release: (() => void) | null = null
    serve((_path, { method, body }) => {
      if (method === 'PUT' && puts().length === 1) {
        return new Promise<Response>((resolve) => {
          release = () => resolve(json(200, report({ ...(body as Partial<Report>), revision: 2 })))
        })
      }
      return undefined
    })
    const { unmountEditor } = renderEditor()
    typeInto('Что сделано', 'one')
    fireEvent.blur(section('Что сделано'))
    await waitFor(() => expect(release).not.toBeNull())
    typeInto('Что сделано', 'one two')
    unmountEditor()
    await act(() => vi.advanceTimersByTimeAsync(100))
    // No parallel save with the same revision.
    expect(puts()).toHaveLength(1)

    await act(async () => release!())
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ done: 'one two', revision: 2 })
  })

  it('unmounting after a failed save retries it, and a final failure offers Copy my text', async () => {
    useFakeTimers()
    const writeText = vi.fn().mockResolvedValue(undefined)
    stubClipboard(writeText)
    serve((_path, { method }) => {
      if (method === 'PUT') throw new TypeError('Failed to fetch')
      return undefined
    })
    const { unmountEditor } = renderEditor()
    typeInto('Сложности', 'Мешал CI')
    await act(() => vi.advanceTimersByTimeAsync(1600))
    expect(
      await screen.findByText("Couldn't save. Your text is still here; we'll try again when you type."),
    ).toBeInTheDocument()
    expect(puts()).toHaveLength(1)

    unmountEditor()
    await waitFor(() => expect(puts()).toHaveLength(2))
    expect(puts()[1].body).toMatchObject({ problems: 'Мешал CI', revision: 1 })
    expect(await screen.findByText("Couldn't save your latest report edits.")).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Copy my text' }))
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        'Что сделано\n- UL-3 Login page\n- UL-9 Ghost ticket\n\nЧто планируем\n- UL-5 Signup form\n\nСложности\nМешал CI',
      ),
    )
  })
})

describe('EditReport: regenerate, hints and resubmission', () => {
  it('Regenerate asks first: Keep my text sends nothing, Rebuild draft replaces all three sections', async () => {
    serve((path) =>
      path === '/reports/7/regenerate'
        ? json(200, report({ done: '- UL-11 Fresh', planned: '- UL-12 Next', problems: '', revision: 4 }))
        : undefined,
    )
    renderEditor()

    fireEvent.click(screen.getByRole('button', { name: /Regenerate from activity/ }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const confirm = openDialogs()[0]
    expect(confirm).toHaveTextContent("Rebuild the draft from this week's activity?")
    expect(
      within(confirm).getByText(
        "This replaces all three sections with a fresh draft, including what you wrote yourself, and clears «Сложности». Your submitted reports don't change.",
      ),
    ).toBeInTheDocument()
    fireEvent.click(within(confirm).getByRole('button', { name: 'Keep my text' }))
    await waitFor(() => expect(openDialogs()).toHaveLength(0))
    expect(regenerates()).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: /Regenerate from activity/ }))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    const rebuild = within(openDialogs()[0]).getByRole('button', { name: 'Rebuild draft' })
    expect(rebuild).toHaveClass('ant-btn-dangerous')
    fireEvent.click(rebuild)
    expect(await screen.findByText('Draft rebuilt from your activity.')).toBeInTheDocument()
    expect(regenerates()).toHaveLength(1)
    expect(regenerates()[0].body).toEqual({ revision: 1 })
    expect(section('Что сделано').value).toBe('- UL-11 Fresh')
    expect(section('Что планируем').value).toBe('- UL-12 Next')
    expect(section('Сложности').value).toBe('')

    // The next save carries the regenerated revision.
    typeInto('Сложности', 'Нет')
    fireEvent.blur(section('Сложности'))
    await waitFor(() => expect(puts()).toHaveLength(1))
    expect(puts()[0].body).toMatchObject({ revision: 4 })
  })

  it('Regenerate carries the revision of the save it waited for, and a stale one keeps the text', async () => {
    serve((path) =>
      path === '/reports/7/regenerate' ? json(409, { detail: 'x', code: 'stale_draft' }) : undefined,
    )
    renderEditor()
    typeInto('Сложности', 'Мешал CI')

    fireEvent.click(screen.getByRole('button', { name: /Regenerate from activity/ }))
    // The pending edit is saved first (revision 1 → 2), so the regenerate is confirmed against 2.
    await waitFor(() => expect(puts()).toHaveLength(1))
    await waitFor(() => expect(openDialogs()).toHaveLength(1))
    fireEvent.click(within(openDialogs()[0]).getByRole('button', { name: 'Rebuild draft' }))
    await waitFor(() => expect(regenerates()).toHaveLength(1))
    expect(regenerates()[0].body).toEqual({ revision: 2 })
    expect(await screen.findByRole('button', { name: 'Reload draft' })).toBeInTheDocument()
    expect(section('Сложности').value).toBe('Мешал CI')
  })

  it('lists BLOCKED tickets as hints that open in a new tab and never enter the text', async () => {
    serve(() => undefined)
    renderEditor(
      report({ problems: '', blocked_hints: [{ key: 'UL-21', title: 'Waiting for API access' }] }),
    )
    expect(screen.getByText('Your blocked tickets, in case they belong here:')).toBeInTheDocument()
    expect(screen.getByText('UL-21')).toBeInTheDocument()
    const link = screen.getByRole('link', { name: 'Waiting for API access' })
    expect(link).toHaveAttribute('href', '/tickets/UL-21')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(section('Сложности').value).toBe('')
  })

  it('shows no blocked hints block when there are none', () => {
    serve(() => undefined)
    renderEditor()
    expect(screen.queryByText('Your blocked tickets, in case they belong here:')).not.toBeInTheDocument()
  })

  it('lists GitHub hints after the blocked hints, links only safe GitHub URLs, never enters the text', async () => {
    serve(() => undefined)
    renderEditor(
      report({
        problems: '',
        blocked_hints: [{ key: 'UL-21', title: 'Waiting for API access' }],
        github_hints: [
          { text: 'PR #12 ждёт ревью 3 дня', url: 'https://github.com/org/repo/pull/12' },
          { text: 'PR #14: CI падает', url: 'http://evil.test/pull/14' },
          { text: 'PR #15: CI падает', url: null },
        ],
      }),
    )
    const blocked = screen.getByText('Your blocked tickets, in case they belong here:')
    const label = screen.getByText('From GitHub, in case they belong here:')
    expect(blocked.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const link = screen.getByRole('link', { name: 'PR #12 ждёт ревью 3 дня' })
    expect(link).toHaveAttribute('href', 'https://github.com/org/repo/pull/12')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')

    expect(screen.getByText('PR #14: CI падает').closest('a')).toBeNull()
    expect(screen.getByText('PR #15: CI падает').closest('a')).toBeNull()
    expect(screen.queryByRole('link', { name: 'PR #14: CI падает' })).not.toBeInTheDocument()
    expect(section('Сложности').value).toBe('')
  })

  it('lists daily blockers between the blocked and GitHub hints, display only, never in the text', () => {
    serve(() => undefined)
    renderEditor(
      report({
        problems: '',
        blocked_hints: [{ key: 'UL-21', title: 'Waiting for API access' }],
        daily_hints: [
          { day: '2026-11-10', text: 'жду контракт событий доски (UL-52)', tickets: ['UL-52'] },
          { day: '2026-11-12', text: '<b>Нет доступа</b>', tickets: [] },
        ],
        github_hints: [{ text: 'PR #15: CI падает', url: null }],
      }),
    )
    const blocked = screen.getByText('Your blocked tickets, in case they belong here:')
    const daily = screen.getByText('From your dailies, in case they belong here:')
    const github = screen.getByText('From GitHub, in case they belong here:')
    expect(blocked.compareDocumentPosition(daily) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(daily.compareDocumentPosition(github) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const line = 'Tue, Nov 10 — жду контракт событий доски (UL-52)'
    const row = screen.getByText(line)
    expect(row).toHaveAttribute('title', line)
    expect(row.closest('a')).toBeNull()
    // React text, never markup.
    expect(screen.getByText('Thu, Nov 12 — <b>Нет доступа</b>')).toBeInTheDocument()
    // No Insert action: the only buttons are the editor's own.
    expect(screen.queryByRole('button', { name: /insert/i })).not.toBeInTheDocument()

    fireEvent.click(row)
    expect(section('Сложности').value).toBe('')
    expect(puts()).toHaveLength(0)
  })

  it('shows no daily hints block when there are none', () => {
    serve(() => undefined)
    renderEditor(report({ daily_hints: [] }))
    expect(screen.queryByText('From your dailies, in case they belong here:')).not.toBeInTheDocument()
    renderEditor()
    expect(screen.queryByText('From your dailies, in case they belong here:')).not.toBeInTheDocument()
  })

  it('renders GitHub hint text as text, never as markup', () => {
    serve(() => undefined)
    renderEditor(report({ github_hints: [{ text: '<b>PR #1</b>', url: null }] }))
    expect(screen.getByText('<b>PR #1</b>')).toBeInTheDocument()
  })

  it('shows no GitHub hints block when there are none', () => {
    serve(() => undefined)
    renderEditor()
    expect(screen.queryByText('From GitHub, in case they belong here:')).not.toBeInTheDocument()
  })

  it('after a submission: Submit again, the version line and the updated-report modal', async () => {
    serve(() => undefined)
    renderEditor(
      report({
        status: 'submitted',
        submitted_at: '2026-11-13T13:20:00Z',
        latest_submission: {
          version: 2,
          submitted_at: '2026-11-13T13:20:00Z',
          done: 'a',
          planned: 'b',
          problems: 'c',
          rendered_text: 'x',
        },
      }),
    )
    expect(screen.getByText(/^Submitted .+ · version 2$/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /Submit again/ }))
    expect(await screen.findByText('Submit an updated report for 2026-W46?')).toBeInTheDocument()
    expect(screen.getByText('Your lead sees the new version. Earlier versions are kept.')).toBeInTheDocument()
    expect(submits()[0].body).toMatchObject({ confirm: false })
  })

  it('edited after submit: the Submitted line says to submit again', () => {
    serve(() => undefined)
    renderEditor(
      report({
        status: 'edited_after_submit',
        submitted_at: '2026-11-13T13:20:00Z',
        latest_submission: {
          version: 1,
          submitted_at: '2026-11-13T13:20:00Z',
          done: 'a',
          planned: 'b',
          problems: 'c',
          rendered_text: 'x',
        },
      }),
    )
    expect(
      screen.getByText(
        /^Submitted .+\. You've changed it since; submit again so your lead sees the changes\.$/,
      ),
    ).toBeInTheDocument()
  })
})

describe('ReportStatusTag and reportStatusCopy', () => {
  const renderTag = (status: Report['status']) => render(<App><ReportStatusTag status={status} /></App>)

  it('not_started is a neutral tag without an icon', () => {
    renderTag('not_started')
    const tag = screen.getByText('Not started').closest('.ant-tag')!
    expect(tag).not.toHaveClass('ant-tag-success')
    expect(tag.querySelector('.anticon')).toBeNull()
  })

  it('draft is a neutral tag with EditOutlined', () => {
    renderTag('draft')
    const tag = screen.getByText('Draft').closest('.ant-tag')!
    expect(tag).not.toHaveClass('ant-tag-success')
    expect(tag.querySelector('.anticon-edit')).not.toBeNull()
  })

  it('submitted is a success tag with CheckCircleOutlined', () => {
    renderTag('submitted')
    const tag = screen.getByText('Submitted').closest('.ant-tag')!
    expect(tag).toHaveClass('ant-tag-success')
    expect(tag.querySelector('.anticon-check-circle')).not.toBeNull()
  })

  it('edited_after_submit is the success tag plus a secondary note', () => {
    renderTag('edited_after_submit')
    expect(screen.getByText('Submitted').closest('.ant-tag')).toHaveClass('ant-tag-success')
    expect(screen.getByText('· edited after submit')).toBeInTheDocument()
  })

  it('gives the My work sentence and button per status', () => {
    expect(reportStatusCopy('not_started').button).toBe('Start my report')
    expect(reportStatusCopy('not_started').sentence({ cycleKey: '2026-W46' })).toBe(
      "You haven't started your report for 2026-W46.",
    )
    expect(reportStatusCopy('draft').button).toBe('Open my report')
    expect(reportStatusCopy('draft').sentence({ cycleKey: '2026-W46', timestamp: '16:20' })).toBe(
      "Your draft was last saved 16:20. It isn't submitted yet.",
    )
    expect(reportStatusCopy('submitted').button).toBe('View my report')
    expect(reportStatusCopy('submitted').primary).toBe(false)
    expect(reportStatusCopy('edited_after_submit').sentence({ cycleKey: 'k', timestamp: '16:20' })).toBe(
      'Submitted 16:20, then edited. Submit again so your lead sees the changes.',
    )
  })
})
