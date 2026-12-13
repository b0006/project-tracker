import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { clearAccessToken, setAccessToken } from '@/shared/api'
import { isFootnoteAnchor } from './footnoteIds'
import { Markdown } from './Markdown'

// Attachment links/images (AttachmentFile) read the language context for their error and
// loading copy; the mock pins English, as every other English-asserting suite here.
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

const renderMd = (md: string) =>
  render(
    <MemoryRouter>
      <Markdown>{md}</Markdown>
    </MemoryRouter>,
  )

describe('Markdown ticket autolinks', () => {
  it.each(['See UL-42 now', 'See ul-42 now', 'See #42 now', 'UL-42', '(#42).'])(
    'links %j as UL-42 to /tickets/UL-42',
    (md) => {
      renderMd(md)
      const link = screen.getByRole('link', { name: 'UL-42' })
      expect(link).toHaveAttribute('href', '/tickets/UL-42')
    },
  )

  it.each(['abc#42x', 'UL-42x', 'abc#42', 'XUL-42', '#0 and UL-0'])('leaves %j as plain text', (md) => {
    renderMd(md)
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText(md)).toBeInTheDocument()
  })

  it('links several refs in one paragraph', () => {
    renderMd('Blocked by #7, see UL-8')
    expect(screen.getByRole('link', { name: 'UL-7' })).toHaveAttribute('href', '/tickets/UL-7')
    expect(screen.getByRole('link', { name: 'UL-8' })).toHaveAttribute('href', '/tickets/UL-8')
  })
})

const renderDocs = (md: string, extra: Record<string, unknown> = {}) =>
  render(
    <MemoryRouter>
      <Markdown headingIds ticketHashRefs={false} {...extra}>
        {md}
      </Markdown>
    </MemoryRouter>,
  )

describe('Markdown link rule (every mode)', () => {
  it('renders a /docs link as an in-app router link with no target', () => {
    renderMd('[a](/docs/tracker/architecture#data-model)')
    const link = screen.getByRole('link', { name: 'a' })
    expect(link).toHaveAttribute('href', '/docs/tracker/architecture#data-model')
    expect(link).not.toHaveAttribute('target')
    expect(link).not.toHaveAttribute('rel')
  })

  it('never treats a protocol-relative //host link as in-app', () => {
    const { container } = renderMd('[a](//evil.example/x)')
    expect(screen.queryByRole('link', { name: 'a' })).toBeNull()
    expect(container.querySelector('[href*="evil.example"]')).toBeNull()
    expect(screen.getByText('a')).toBeInTheDocument()
  })

  it('never treats an external URL with an in-app looking path as in-app', () => {
    renderMd('[a](https://evil.example/docs/tracker/architecture)')
    expect(screen.getByRole('link', { name: 'a' })).toHaveAttribute('target', '_blank')
  })

  it('renders an absolute link on this origin as a router link to its path, search and hash', () => {
    renderMd(`[a](${window.location.origin}/docs/guides/mcp-setup?x=1#ключи-задач)`)
    const link = screen.getByRole('link', { name: 'a' })
    expect(link.getAttribute('href')).toBe(
      `/docs/guides/mcp-setup?x=1#${encodeURIComponent('ключи-задач')}`,
    )
    expect(link).not.toHaveAttribute('target')
  })

  it('opens an external link in a new tab with noopener noreferrer', () => {
    renderMd('[a](https://example.com/page)')
    const link = screen.getByRole('link', { name: 'a' })
    expect(link).toHaveAttribute('href', 'https://example.com/page')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
    expect(link.getAttribute('rel')).toContain('noreferrer')
  })

  it('opens a mailto link in a new tab too', () => {
    renderMd('[mail](mailto:lead@example.com)')
    expect(screen.getByRole('link', { name: 'mail' })).toHaveAttribute('target', '_blank')
  })

  it('keeps a bare #anchor a plain in-page link', () => {
    renderMd('[x](#data-model)')
    const link = screen.getByRole('link', { name: 'x' })
    expect(link).toHaveAttribute('href', '#data-model')
    expect(link).not.toHaveAttribute('target')
  })

  it('renders no javascript: href', () => {
    const { container } = renderMd('[x](javascript:alert(1))')
    expect(container.querySelector('[href^="javascript"]')).toBeNull()
    expect(screen.getByText('x')).toBeInTheDocument()
  })
})

describe('Markdown links to this origin (CR-01, WR-01, WR-05)', () => {
  const isRouterLink = (el: HTMLElement) => el.hasAttribute('data-discover')

  it('keeps an attachment link a plain same-tab link, never a router link', () => {
    renderMd('[spec.pdf](/api/v1/attachments/5)')
    const link = screen.getByRole('link', { name: 'spec.pdf' })
    expect(link).toHaveAttribute('href', '/api/v1/attachments/5')
    expect(isRouterLink(link)).toBe(false)
    expect(link).not.toHaveAttribute('target')
  })

  it('keeps /mcp and an unknown path plain links too', () => {
    renderMd('[m](/mcp) and [u](/healthz)')
    for (const name of ['m', 'u']) {
      expect(isRouterLink(screen.getByRole('link', { name }))).toBe(false)
    }
  })

  it('makes /docs and the other app routes router links', () => {
    renderMd('[d](/docs/tracker/architecture) [t](/tickets/UL-4) [b](/board?label=x) [h](/)')
    for (const name of ['d', 't', 'b', 'h']) {
      expect(isRouterLink(screen.getByRole('link', { name }))).toBe(true)
    }
  })

  it('keeps an attachment link working in a ticket body and in a comment', () => {
    // Tickets and comments render through the same default mode.
    renderMd('Logs attached: [server.log](/api/v1/attachments/12)\n\n- see [trace.txt](/api/v1/attachments/13)')
    const body = screen.getByRole('link', { name: 'server.log' })
    const item = screen.getByRole('link', { name: 'trace.txt' })
    expect(body).toHaveAttribute('href', '/api/v1/attachments/12')
    expect(item).toHaveAttribute('href', '/api/v1/attachments/13')
    expect(isRouterLink(body) || isRouterLink(item)).toBe(false)
  })

  it('refuses a same-origin URL whose path starts with //', () => {
    const { container } = renderMd(`[a](${window.location.origin}//evil.example/login)`)
    expect(screen.queryByRole('link', { name: 'a' })).toBeNull()
    expect(container.querySelector('[href*="evil.example"]')).toBeNull()
  })

  it('refuses a relative path that normalises to //host', () => {
    const { container } = renderMd('[a](/.//evil.example/x)')
    expect(screen.queryByRole('link', { name: 'a' })).toBeNull()
    expect(container.querySelector('[href*="evil.example"]')).toBeNull()
  })

  it('resolves relative links against the current page instead of dropping them', () => {
    renderMd('[rel](guides/x) and [q](?a=1)')
    const rel = screen.getByRole('link', { name: 'rel' })
    expect(rel.getAttribute('href')).toBe(new URL('guides/x', window.location.href).pathname)
    expect(screen.getByRole('link', { name: 'q' }).getAttribute('href')).toContain('?a=1')
  })

  it('keeps a link title on router, plain and external links', () => {
    renderMd('[a](/docs/x "Doc") [b](/api/v1/attachments/1 "File") [c](https://e.com "Ext")')
    expect(screen.getByRole('link', { name: 'a' })).toHaveAttribute('title', 'Doc')
    expect(screen.getByRole('link', { name: 'b' })).toHaveAttribute('title', 'File')
    expect(screen.getByRole('link', { name: 'c' })).toHaveAttribute('title', 'Ext')
  })
})

describe('Markdown ticketHashRefs', () => {
  it('docs mode leaves #42 as text and still links UL-42', () => {
    renderDocs('Fixed in #42, see UL-42')
    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', '/tickets/UL-42')
    expect(screen.getByText(/Fixed in #42/)).toBeInTheDocument()
  })

  it('links both forms by default', () => {
    renderMd('Fixed in #41, see UL-42')
    expect(screen.getByRole('link', { name: 'UL-41' })).toHaveAttribute('href', '/tickets/UL-41')
    expect(screen.getByRole('link', { name: 'UL-42' })).toHaveAttribute('href', '/tickets/UL-42')
  })
})

describe('Markdown linkableTicketIds', () => {
  const renderLinkable = (md: string, ids?: ReadonlySet<number>, hashRefs = true) =>
    render(
      <MemoryRouter>
        <Markdown ticketHashRefs={hashRefs} linkableTicketIds={ids}>
          {md}
        </Markdown>
      </MemoryRouter>,
    )

  it('links only the refs in the set and leaves the others as text', () => {
    renderLinkable('UL-1 and UL-2', new Set([1]))
    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', '/tickets/UL-1')
    expect(screen.getByText(/and UL-2/)).toBeInTheDocument()
  })

  it('links every ref without the prop, as before', () => {
    renderLinkable('UL-1 and UL-2')
    expect(screen.getByRole('link', { name: 'UL-1' })).toHaveAttribute('href', '/tickets/UL-1')
    expect(screen.getByRole('link', { name: 'UL-2' })).toHaveAttribute('href', '/tickets/UL-2')
  })

  it('applies the set inside list items too', () => {
    renderLinkable('- UL-1\n- UL-9', new Set([1]))
    expect(screen.getAllByRole('link')).toHaveLength(1)
    expect(screen.getByText('UL-9')).toBeInTheDocument()
  })

  it('keeps "PR #23" as text with ticketHashRefs false, even when 23 is linkable', () => {
    renderLinkable('PR #23 на ревью, UL-23', new Set([23]), false)
    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', '/tickets/UL-23')
    expect(screen.getByText(/PR #23 на ревью/)).toBeInTheDocument()
  })
})

describe('Markdown images', () => {
  it('renders an external image as an "Image: alt" link in a new tab, never an img', () => {
    const { container } = renderMd('![logo](https://example.com/a.png)')
    expect(container.querySelector('img')).toBeNull()
    const link = screen.getByRole('link', { name: 'Image: logo' })
    expect(link).toHaveAttribute('href', 'https://example.com/a.png')
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
  })

  it('names an external image without alt by its host', () => {
    renderMd('![](https://cdn.example.org/a.png)')
    expect(screen.getByRole('link', { name: 'Image: cdn.example.org' })).toBeInTheDocument()
  })

})

describe('Markdown docs mode', () => {
  it('does not render a raw script element', () => {
    const { container } = renderDocs('<script>window.x = 1</script>\n\n## Title')
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('h2')).toHaveAttribute('id', 'title')
  })

  it('gives a fenced "# not a heading" no heading element', () => {
    const { container } = renderDocs('```bash\n# not a heading\n```\n')
    expect(container.querySelector('h1, h2, h3, h4, h5, h6')).toBeNull()
    expect(container.querySelector('pre')).not.toBeNull()
  })

  it('sets ids without the user-content- prefix, tabIndex -1 and the heading link slot', () => {
    const { container } = renderDocs('# Top\n\n## Пятничный отчёт\n\n##### Deep', {
      renderHeadingLink: (anchor: string, text: string) => (
        <button type="button" data-anchor={anchor}>{`Copy ${text}`}</button>
      ),
    })
    const h2 = container.querySelector('h2')
    expect(h2).toHaveAttribute('id', 'пятничный-отчёт')
    expect(h2).toHaveAttribute('tabindex', '-1')
    expect(screen.getByRole('button', { name: 'Copy Пятничный отчёт' })).toHaveAttribute(
      'data-anchor',
      'пятничный-отчёт',
    )
    expect(container.querySelector('h5')).toHaveAttribute('id', 'deep')
    expect(screen.queryByRole('button', { name: 'Copy Deep' })).toBeNull()
    expect(container.innerHTML).not.toContain('user-content-')
  })

  it('wraps a table in its own horizontal scroll box', () => {
    const { container } = renderMd('| a | b |\n|---|---|\n| 1 | 2 |\n')
    const table = container.querySelector('table')
    expect(table?.parentElement).toHaveStyle({ overflowX: 'auto' })
  })

  it('lets a code block scroll inside its box', () => {
    const { container } = renderMd('```\n' + 'x'.repeat(400) + '\n```\n')
    expect(container.querySelector('pre')).toHaveStyle({ overflowX: 'auto', maxWidth: '100%' })
  })

  it('leaves ticket and comment headings without ids by default', () => {
    const { container } = renderMd('## Title')
    expect(container.querySelector('h2')).not.toHaveAttribute('id')
  })
})

describe('Markdown re-renders (WR-03)', () => {
  it('keeps headings and their link buttons mounted, and focus on them, across re-renders', () => {
    const md = '## Overview\n\nText'
    const link = (anchor: string, text: string) => (
      <button type="button" data-anchor={anchor}>{`Copy ${text}`}</button>
    )
    const tree = (render: typeof link) => (
      <MemoryRouter>
        <Markdown headingIds ticketHashRefs={false} renderHeadingLink={render}>
          {md}
        </Markdown>
      </MemoryRouter>
    )
    const { container, rerender } = render(tree(link))
    const h2 = container.querySelector('h2')
    const button = screen.getByRole('button', { name: 'Copy Overview' })
    button.focus()
    // A new (inline) renderHeadingLink on every parent render, as DocView passed before.
    rerender(tree((a, t) => link(a, t)))
    rerender(tree((a, t) => link(a, t)))
    expect(container.querySelector('h2')).toBe(h2)
    expect(screen.getByRole('button', { name: 'Copy Overview' })).toBe(button)
    expect(document.activeElement).toBe(button)
  })
})

describe('Markdown linked images and footnotes (WR-04, WR-09)', () => {
  it('renders a badge inside a link as one link to the outer target, never nested anchors', () => {
    const { container } = renderMd('[![CI](https://img.shields.io/x.svg)](https://github.com/x)')
    expect(container.querySelector('a a')).toBeNull()
    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveAttribute('href', 'https://github.com/x')
    expect(links[0]).toHaveTextContent('Image: CI')
  })

  it('keeps footnote ids and aria so the reference and the back-reference have targets', () => {
    const { container } = renderMd('Text[^1]\n\n[^1]: Note.\n')
    const ref = container.querySelector('a[data-footnote-ref]')
    const back = container.querySelector('a[data-footnote-backref]')
    expect(ref).not.toBeNull()
    expect(back).not.toBeNull()
    const refTarget = ref!.getAttribute('href')!.slice(1)
    const backTarget = back!.getAttribute('href')!.slice(1)
    expect(container.querySelector(`[id="${refTarget}"]`)?.tagName).toBe('LI')
    expect(ref).toHaveAttribute('id', backTarget)
    const label = ref!.getAttribute('aria-describedby')!
    expect(container.querySelector(`[id="${label}"]`)).toHaveTextContent('Footnotes')
  })

  it('gives each instance its own footnote ids, so two bodies on one page never collide (R2 IN-02)', () => {
    const { container } = render(
      <MemoryRouter>
        <Markdown>{'A[^1]\n\n[^1]: First.\n'}</Markdown>
        <Markdown>{'B[^1]\n\n[^1]: Second.\n'}</Markdown>
        <Markdown headingIds ticketHashRefs={false}>{'C[^1]\n\n[^1]: Third.\n'}</Markdown>
      </MemoryRouter>,
    )
    const ids = [...container.querySelectorAll('[id]')].map((el) => el.id)
    expect(ids.length).toBe(9)
    expect(new Set(ids).size).toBe(ids.length)
    // Every reference still points at its own body's note.
    for (const ref of container.querySelectorAll('a[data-footnote-ref]')) {
      const body = ref.closest('.markdown-body')!
      expect(body.querySelector(`[id="${ref.getAttribute('href')!.slice(1)}"]`)).not.toBeNull()
    }
    // The doc body's ids are fixed, so a footnote deep link survives a reload.
    expect(ids).toContain('user-content-Doc-fn-1')
    expect(ids.every((id) => isFootnoteAnchor(id))).toBe(true)
  })

  it('a heading slug is never a footnote anchor (R2 IN-03)', () => {
    expect(isFootnoteAnchor('user-content-fn-1')).toBe(false)
    expect(isFootnoteAnchor('user-content-doc-fn-1')).toBe(false)
    expect(isFootnoteAnchor('user-content-Doc-fnref-1')).toBe(true)
  })

  it('keeps the footnotes label hidden in docs mode: no anchor, no link slot, no docs heading', () => {
    const { container } = renderDocs('## Notes\n\nText[^1]\n\n[^1]: Note.\n', {
      renderHeadingLink: (anchor: string) => <button type="button">{`Copy ${anchor}`}</button>,
    })
    const label = container.querySelector('h2.sr-only')
    expect(label).not.toBeNull()
    expect(label).not.toHaveAttribute('id', 'footnotes')
    expect(label).toHaveStyle({ position: 'absolute' })
    expect(screen.getAllByRole('button')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Copy notes' })).toBeInTheDocument()
  })

  it('makes docs h5 and h6 focusable deep-link targets', () => {
    const { container } = renderDocs('##### Five\n\n###### Six')
    expect(container.querySelector('h5')).toHaveAttribute('tabindex', '-1')
    expect(container.querySelector('h6')).toHaveAttribute('tabindex', '-1')
  })
})

describe('Markdown empty heading slugs (WR-02)', () => {
  it('gives a symbols-only heading no id and no link slot, and keeps the counters aligned', () => {
    const { container } = renderDocs('## ✅\n\n## !!!\n\n## Intro\n\n## Intro', {
      renderHeadingLink: (anchor: string) => <button type="button">{`Copy ${anchor}`}</button>,
    })
    const [check, bang, intro, intro2] = Array.from(container.querySelectorAll('h2'))
    expect(check).not.toHaveAttribute('id')
    // The second empty slug is the server's `-1`: kept, so later anchors match.
    expect(bang).toHaveAttribute('id', '-1')
    expect(intro).toHaveAttribute('id', 'intro')
    expect(intro2).toHaveAttribute('id', 'intro-1')
    expect(screen.queryByRole('button', { name: 'Copy ' })).toBeNull()
  })
})

describe('Markdown attachments load with the access token (R2 WR-01)', () => {
  const fetchMock = vi.fn()
  const createObjectURL = vi.fn<(obj: Blob | MediaSource) => string>(() => 'blob:mock')
  const revokeObjectURL = vi.fn()
  const realCreate = URL.createObjectURL
  const realRevoke = URL.revokeObjectURL

  const file = (type: string, name = 'shot.png') =>
    new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47]), {
      headers: {
        'Content-Type': type,
        'Content-Disposition': `inline; filename="x"; filename*=UTF-8''${encodeURIComponent(name)}`,
      },
    })

  const renderInApp = (md: string) =>
    render(
      <MemoryRouter>
        <App>
          <Markdown>{md}</Markdown>
        </App>
      </MemoryRouter>,
    )

  beforeEach(() => {
    vi.clearAllMocks()
    createObjectURL.mockImplementation(() => 'blob:mock')
    fetchMock.mockImplementation(async () => file('image/png'))
    vi.stubGlobal('fetch', fetchMock)
    URL.createObjectURL = createObjectURL
    URL.revokeObjectURL = revokeObjectURL
    setAccessToken('test-token')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    URL.createObjectURL = realCreate
    URL.revokeObjectURL = realRevoke
    clearAccessToken()
  })

  const authHeader = (call: unknown[]) =>
    (call[1] as RequestInit).headers as Record<string, string>

  it('a click on an attachment link fetches it with the Bearer token and downloads it, no navigation', async () => {
    fetchMock.mockImplementation(async () => file('application/octet-stream', 'spec v2.pdf'))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    renderInApp('[spec.pdf](/api/v1/attachments/5)')
    const link = screen.getByRole('link', { name: 'spec.pdf' })
    expect(link).toHaveAttribute('href', '/api/v1/attachments/5')
    const event = new MouseEvent('click', { bubbles: true, cancelable: true })
    link.dispatchEvent(event)
    expect(event.defaultPrevented).toBe(true)
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/v1\/attachments\/5$/)
    expect(authHeader(fetchMock.mock.calls[0])).toEqual({ Authorization: 'Bearer test-token' })
    // The temporary download link carries the server's file name, never an error body.
    expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe('spec v2.pdf')
    expect((createObjectURL.mock.calls[0][0] as Blob).type).toBe('application/octet-stream')
  })

  it('a same-origin absolute attachment URL behaves the same', async () => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => window)
    renderInApp(`[s](${window.location.origin}/api/v1/attachments/7?x=1)`)
    fireEvent.click(screen.getByRole('link', { name: 's' }))
    await waitFor(() => expect(open).toHaveBeenCalledWith('blob:mock', '_blank'))
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/api\/v1\/attachments\/7$/)
  })

  it('an image attachment opens in a new tab from a blob typed by the server', async () => {
    const open = vi.spyOn(window, 'open').mockImplementation(() => window)
    renderInApp('[shot](/api/v1/attachments/3)')
    fireEvent.click(screen.getByRole('link', { name: 'shot' }))
    await waitFor(() => expect(open).toHaveBeenCalledWith('blob:mock', '_blank'))
    expect((createObjectURL.mock.calls[0][0] as Blob).type).toBe('image/png')
  })

  it('an expired access token refreshes once and the fetch retries with the new one', async () => {
    const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
    const fresh = `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
    let attachmentCalls = 0
    fetchMock.mockImplementation(async (url: unknown) => {
      if (String(url).endsWith('/auth/refresh')) {
        return new Response(JSON.stringify({ access_token: fresh }), {
          headers: { 'Content-Type': 'application/json' },
        })
      }
      attachmentCalls += 1
      return attachmentCalls === 1 ? new Response('{}', { status: 401 }) : file('image/png')
    })
    renderInApp('![shot.png](/api/v1/attachments/1)')
    expect(await screen.findByRole('img', { name: 'shot.png' })).toHaveAttribute('src', 'blob:mock')
    const retry = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/attachments/1'))[1]
    expect(authHeader(retry)).toEqual({ Authorization: `Bearer ${fresh}` })
  })

  it('a failed download shows the mapped error and saves nothing', async () => {
    fetchMock.mockImplementation(
      async () =>
        new Response(JSON.stringify({ detail: 'raw', code: 'forbidden' }), {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        }),
    )
    renderInApp('[spec.pdf](/api/v1/attachments/5)')
    fireEvent.click(screen.getByRole('link', { name: 'spec.pdf' }))
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it('renders a pasted screenshot from an authenticated blob URL and revokes it on unmount', async () => {
    const { unmount } = renderInApp('![shot.png](/api/v1/attachments/1)')
    const img = await screen.findByRole('img', { name: 'shot.png' })
    expect(img).toHaveAttribute('src', 'blob:mock')
    expect(authHeader(fetchMock.mock.calls[0])).toEqual({ Authorization: 'Bearer test-token' })
    expect(revokeObjectURL).not.toHaveBeenCalled()
    unmount()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock')
  })

  it('an attachment image that is no inline image by the server shows as a link to the file', async () => {
    fetchMock.mockImplementation(async () => file('application/octet-stream'))
    const { container } = renderInApp('![x.svg](/api/v1/attachments/2)')
    const link = await screen.findByRole('link', { name: 'x.svg' })
    expect(link).toHaveAttribute('href', '/api/v1/attachments/2')
    expect(container.querySelector('img')).toBeNull()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it('a non-attachment same-origin image still renders as a plain img', () => {
    const { container } = renderMd('![logo](/favicon.svg)')
    expect(container.querySelector('img')).toHaveAttribute('src', '/favicon.svg')
    expect(fetchMock).not.toHaveBeenCalled()
  })
})

describe('Markdown app-route case and relative images (R2 IN-05)', () => {
  it('makes /Docs/x a router link, as the router would match it', () => {
    renderMd('[d](/Docs/tracker/architecture)')
    expect(screen.getByRole('link', { name: 'd' })).toHaveAttribute('data-discover')
  })

  it('renders a relative image as its alt text, never a broken img', () => {
    const { container } = renderMd('![diagram](img.png)')
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText('diagram')).toBeInTheDocument()
  })
})
