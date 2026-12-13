import { render, screen, waitFor } from '@testing-library/react'
import { ConfigProvider, theme } from 'antd'
import type { ReactNode } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Markdown } from './Markdown'
import {
  __resetMermaidForTests,
  __setMermaidImporterForTests,
  MERMAID_MAX_CHARS,
} from './mermaidLoader'

// The fallback/busy/source lines read the language context (13-16); the mock pins English.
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

// jsdom cannot run mermaid's renderer (RESEARCH Pitfall 4); vitest applies this mock to the
// loader's dynamic import too. mermaid.contract.test.ts checks the real parser.
const mermaidMock = vi.hoisted(() => ({
  initialize: vi.fn(),
  render: vi.fn<(id: string, source: string) => Promise<{ svg: string }>>(),
}))
vi.mock('mermaid', () => ({ default: mermaidMock }))

const ER = '```mermaid\nerDiagram\n  A ||--o{ B : has\n```\n'
const ER_TEXT = 'erDiagram\n  A ||--o{ B : has\n'

const renderDocs = (md: string) =>
  render(
    <MemoryRouter>
      <Markdown headingIds>{md}</Markdown>
    </MemoryRouter>,
  )

const docsTree = (md: string) => (
  <MemoryRouter>
    <Markdown headingIds>{md}</Markdown>
  </MemoryRouter>
)

const fence = (text: string) => `\`\`\`mermaid\n${text}\`\`\`\n`
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

/** A fence whose text (with its closing newline) is exactly `length` characters. */
const sourceOf = (length: number) => `erDiagram\n${'A'.repeat(length - 11)}\n`

const deferred = <T,>() => {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

const svgOf = (testId: string) => ({ svg: `<svg data-testid="${testId}"></svg>` })

beforeEach(() => {
  __resetMermaidForTests()
  mermaidMock.initialize.mockClear()
  mermaidMock.render.mockReset()
  mermaidMock.render.mockImplementation(async () => ({ svg: '<svg data-testid="mmd"></svg>' }))
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('MermaidBlock', () => {
  it("test tracer: a mermaid fence on a docs page renders mermaid's svg", async () => {
    renderDocs(`# T\n\n${ER}`)
    const svg = await screen.findByTestId('mmd')
    expect(screen.getByRole('img', { name: 'Diagram' })).toContainElement(svg)
    expect(mermaidMock.render).toHaveBeenCalledTimes(1)
    const [id, source] = mermaidMock.render.mock.calls[0]
    expect(id).toMatch(/^mermaidSvg-\d+$/)
    expect(source).toBe(ER_TEXT)
  })

  it('never removes a heading whose anchor looks like a diagram id (WR-02)', async () => {
    // What mermaid.render does first: drop every element in the document with the id it is
    // given, `d` + id and `i` + id (removeExistingElements).
    mermaidMock.render.mockImplementation(async (id: string) => {
      for (const gone of [id, `d${id}`, `i${id}`]) document.getElementById(gone)?.remove()
      return svgOf('mmd')
    })
    const { container, unmount } = renderDocs(
      `# mmd 1\n\n## dmmd 1\n\n## mermaidsvg 1\n\n## dmermaidsvg 1\n\n${ER}`,
    )
    await screen.findByTestId('mmd')
    for (const id of ['mmd-1', 'dmmd-1', 'mermaidsvg-1', 'dmermaidsvg-1']) {
      expect(container.querySelector(`[id="${id}"]`)).not.toBeNull()
    }
    expect(() => unmount()).not.toThrow()
  })

  it('initialises mermaid strictly, on dagre and the classic look, in the light theme', async () => {
    renderDocs(ER)
    await screen.findByTestId('mmd')
    expect(mermaidMock.initialize).toHaveBeenCalled()
    expect(mermaidMock.initialize.mock.calls[0][0]).toMatchObject({
      securityLevel: 'strict',
      htmlLabels: false,
      startOnLoad: false,
      suppressErrorRendering: true,
      layout: 'dagre',
      look: 'classic',
      theme: 'default',
    })
  })

  it('leaves other fences and inline code alone and never loads mermaid for them', async () => {
    const { container } = renderDocs('```js\nconst mermaid = 1\n```\n\nSay `mermaid` here.\n')
    expect(container.querySelector('pre code')).toHaveTextContent('const mermaid = 1')
    expect(screen.getByText('mermaid', { selector: 'code' })).toBeInTheDocument()
    expect(screen.queryByText('Rendering diagram…')).toBeNull()
    await new Promise((resolve) => setTimeout(resolve, 400))
    await waitFor(() => expect(mermaidMock.render).not.toHaveBeenCalled())
    expect(mermaidMock.initialize).not.toHaveBeenCalled()
  })
})

describe('MermaidBlock fallbacks', () => {
  it('shows the code block and a note when mermaid cannot render the source', async () => {
    mermaidMock.render.mockRejectedValue(new Error('Parse error on line 2'))
    const { container } = renderDocs(ER)
    expect(await screen.findByText('Diagram could not be rendered.')).toBeInTheDocument()
    expect(container.querySelector('pre code')).toHaveTextContent('A ||--o{ B : has')
    expect(screen.queryByRole('img', { name: 'Diagram' })).toBeNull()
  })

  it('shows markup in a failed source as text and creates no element from it', async () => {
    mermaidMock.render.mockRejectedValue(new Error('Parse error'))
    const text = 'erDiagram\n  "<img src=x onerror=alert(1)>" ||--o{ B : x\n'
    const { container } = renderDocs(fence(text))
    await screen.findByText('Diagram could not be rendered.')
    expect(container.querySelector('pre code')).toHaveTextContent('<img src=x onerror=alert(1)>')
    expect(container.querySelector('img')).toBeNull()
  })

  it('shows a flowchart-elk diagram as its code block and never hands it to mermaid (WR-04)', async () => {
    renderDocs(fence('flowchart-elk TD\n  A-->B\n'))
    expect(screen.getByText('Diagram could not be rendered.')).toBeInTheDocument()
    await sleep(300)
    expect(mermaidMock.render).not.toHaveBeenCalled()
  })

  it('shows the code block and asks for a reload when the chunk fails, never reloading', async () => {
    const reload = vi.fn()
    vi.stubGlobal('location', { ...window.location, reload })
    __setMermaidImporterForTests(() => Promise.reject(new TypeError('Failed to fetch')))
    const first = renderDocs(ER)
    expect(
      await screen.findByText('Diagram could not be loaded. Reload the page to try again.'),
    ).toBeInTheDocument()
    expect(first.container.querySelector('pre code')).toHaveTextContent('erDiagram')
    expect(mermaidMock.render).not.toHaveBeenCalled()
    expect(reload).not.toHaveBeenCalled()
    vi.unstubAllGlobals()
    first.unmount()

    __setMermaidImporterForTests(async () => ({ default: mermaidMock as never }))
    renderDocs(ER)
    expect(await screen.findByTestId('mmd')).toBeInTheDocument()
  })

  it('never hands a source over the cap to mermaid', async () => {
    const importer = vi.fn(async () => ({ default: mermaidMock as never }))
    __setMermaidImporterForTests(importer)
    const { container } = renderDocs(fence(sourceOf(MERMAID_MAX_CHARS + 1)))
    expect(screen.getByText('This diagram is too large to draw.')).toBeInTheDocument()
    expect(container.querySelector('pre code')).toBeInTheDocument()
    await sleep(400)
    expect(importer).not.toHaveBeenCalled()
    expect(mermaidMock.render).not.toHaveBeenCalled()
  })

  it('renders a source exactly at the cap', async () => {
    renderDocs(fence(sourceOf(MERMAID_MAX_CHARS)))
    await screen.findByTestId('mmd')
    expect(mermaidMock.render.mock.calls[0][1]).toHaveLength(MERMAID_MAX_CHARS)
  })
})

describe('MermaidBlock theme', () => {
  const themed = (dark: boolean, children: ReactNode) => (
    <ConfigProvider theme={{ algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm }}>
      {children}
    </ConfigProvider>
  )

  it('initialises the dark theme in dark mode and re-renders in the light one on a switch', async () => {
    const view = render(themed(true, docsTree(ER)))
    await screen.findByTestId('mmd')
    expect(mermaidMock.initialize).toHaveBeenLastCalledWith(
      expect.objectContaining({ theme: 'dark' }),
    )
    expect(mermaidMock.render).toHaveBeenCalledTimes(1)

    view.rerender(themed(false, docsTree(ER)))
    await waitFor(() => expect(mermaidMock.render).toHaveBeenCalledTimes(2))
    expect(mermaidMock.initialize).toHaveBeenLastCalledWith(
      expect.objectContaining({ theme: 'default' }),
    )
  })
})

describe('MermaidBlock live preview', () => {
  it('renders once, with the latest source, after quick edits', async () => {
    const view = renderDocs(fence('erDiagram\n  A ||--o{ B : one\n'))
    view.rerender(docsTree(fence('erDiagram\n  A ||--o{ B : two\n')))
    view.rerender(docsTree(fence('erDiagram\n  A ||--o{ B : three\n')))
    await screen.findByTestId('mmd')
    await sleep(400)
    expect(mermaidMock.render).toHaveBeenCalledTimes(1)
    expect(mermaidMock.render.mock.calls[0][1]).toBe('erDiagram\n  A ||--o{ B : three\n')
  })

  it('never lets a slow, older render replace a newer diagram', async () => {
    const slow = deferred<{ svg: string }>()
    mermaidMock.render.mockImplementationOnce(() => slow.promise)
    mermaidMock.render.mockImplementationOnce(async () => svgOf('new'))
    const view = renderDocs(fence('erDiagram\n  A ||--o{ B : old\n'))
    await waitFor(() => expect(mermaidMock.render).toHaveBeenCalledTimes(1))

    view.rerender(docsTree(fence('erDiagram\n  A ||--o{ B : new\n')))
    expect(await screen.findByTestId('new')).toBeInTheDocument()
    slow.resolve(svgOf('old'))
    await sleep(50)
    expect(screen.getByTestId('new')).toBeInTheDocument()
    expect(screen.queryByTestId('old')).toBeNull()
  })

  it('gives every diagram on a page its own mmd id', async () => {
    renderDocs(`${ER}\ntext\n\n${fence('erDiagram\n  C ||--o{ D : has\n')}`)
    await waitFor(() => expect(screen.getAllByTestId('mmd')).toHaveLength(2))
    const ids = mermaidMock.render.mock.calls.map(([id]) => id)
    expect(ids).toHaveLength(2)
    ids.forEach((id) => expect(id).toMatch(/^mermaidSvg-\d+$/))
    expect(new Set(ids).size).toBe(2)
  })
})

describe('MermaidBlock layout and modes', () => {
  it('scrolls inside its own box and keeps the source under Show source', async () => {
    const { container } = renderDocs(ER)
    await screen.findByTestId('mmd')
    const box = screen.getByRole('img', { name: 'Diagram' })
    expect(box.style.overflowX).toBe('auto')
    expect(box.style.maxWidth).toBe('100%')
    const summary = screen.getByText('Show source')
    expect(summary.tagName).toBe('SUMMARY')
    const details = summary.closest('details')
    expect(details).not.toBeNull()
    expect(details?.querySelector('pre code')).toHaveTextContent('A ||--o{ B : has')
    expect(container.querySelectorAll('pre')).toHaveLength(1)
  })

  it('renders in ticket mode and with the info string written Mermaid', async () => {
    render(
      <MemoryRouter>
        <Markdown>{'```Mermaid\nerDiagram\n  A ||--o{ B : has\n```\n'}</Markdown>
      </MemoryRouter>,
    )
    await screen.findByTestId('mmd')
    expect(mermaidMock.render.mock.calls[0][1]).toBe(ER_TEXT)
  })

  it('shows a busy box while the diagram loads', () => {
    renderDocs(ER)
    const busy = screen.getByText('Rendering diagram…')
    expect(busy).toHaveAttribute('aria-busy', 'true')
    expect(busy.style.minHeight).toBe('120px')
  })
})
