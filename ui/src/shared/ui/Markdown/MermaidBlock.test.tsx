import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { Markdown } from './Markdown'
import { __resetMermaidForTests } from './mermaidLoader'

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

beforeEach(() => {
  __resetMermaidForTests()
  mermaidMock.initialize.mockClear()
  mermaidMock.render.mockReset()
  mermaidMock.render.mockImplementation(async () => ({ svg: '<svg data-testid="mmd"></svg>' }))
})

describe('MermaidBlock', () => {
  it("test tracer: a mermaid fence on a docs page renders mermaid's svg", async () => {
    renderDocs(`# T\n\n${ER}`)
    const svg = await screen.findByTestId('mmd')
    expect(screen.getByRole('img', { name: 'Diagram' })).toContainElement(svg)
    expect(mermaidMock.render).toHaveBeenCalledTimes(1)
    const [id, source] = mermaidMock.render.mock.calls[0]
    expect(id).toMatch(/^mmd-\d+$/)
    expect(source).toBe(ER_TEXT)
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
