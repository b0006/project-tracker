import { beforeEach, describe, expect, it, vi } from 'vitest'
import { slugify } from '@/shared/lib/docAnchor'
import {
  __resetMermaidForTests,
  __setMermaidImporterForTests,
  isDarkColor,
  loadMermaid,
  MermaidLoadError,
  mermaidConfig,
  nextDiagramId,
} from './mermaidLoader'

const fakeMermaid = () => ({ initialize: vi.fn(), render: vi.fn() })

beforeEach(() => {
  __resetMermaidForTests()
})

describe('isDarkColor', () => {
  it.each([
    ['#ffffff', false],
    ['#fff', false],
    ['#2e2e2e', true],
    ['#141414', true],
    ['#141414ff', true],
    ['rgb(20, 20, 20)', true],
    ['rgba(255,255,255,0.9)', false],
    ['bogus', false],
    ['', false],
    ['rgb(300, 0, 0)', false],
  ])('%j is dark: %s', (color, dark) => {
    expect(isDarkColor(color)).toBe(dark)
  })
})

describe('mermaidConfig', () => {
  it('picks the theme and keeps every hardening key', () => {
    const dark = mermaidConfig(true)
    expect(dark.theme).toBe('dark')
    expect(mermaidConfig(false).theme).toBe('default')
    expect(dark).toMatchObject({
      startOnLoad: false,
      securityLevel: 'strict',
      htmlLabels: false,
      suppressErrorRendering: true,
      maxTextSize: 50_000,
      layout: 'dagre',
      look: 'classic',
      logLevel: 'fatal',
    })
    for (const key of ['er', 'flowchart', 'sequence', 'class', 'state'] as const) {
      expect(dark[key]).toMatchObject({ useMaxWidth: false })
    }
    expect(dark.secure).toEqual(
      expect.arrayContaining([
        'secure',
        'securityLevel',
        'startOnLoad',
        'maxTextSize',
        'suppressErrorRendering',
        'maxEdges',
        'htmlLabels',
        'dompurifyConfig',
        'themeCSS',
        'fontFamily',
        'layout',
        'look',
      ]),
    )
    expect(dark.secure).toHaveLength(12)
  })
})

describe('loadMermaid', () => {
  it('imports once and initialises again only when the theme changes', async () => {
    const mermaid = fakeMermaid()
    const importer = vi.fn(async () => ({ default: mermaid as never }))
    __setMermaidImporterForTests(importer)
    await loadMermaid(false)
    await loadMermaid(false)
    expect(importer).toHaveBeenCalledTimes(1)
    expect(mermaid.initialize).toHaveBeenCalledTimes(1)
    await loadMermaid(true)
    expect(mermaid.initialize).toHaveBeenCalledTimes(2)
    expect(mermaid.initialize).toHaveBeenLastCalledWith(expect.objectContaining({ theme: 'dark' }))
  })

  it('throws MermaidLoadError on a failed import and tries again on the next call', async () => {
    const mermaid = fakeMermaid()
    const importer = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch dynamically imported module'))
      .mockResolvedValueOnce({ default: mermaid })
    __setMermaidImporterForTests(importer)
    await expect(loadMermaid(false)).rejects.toBeInstanceOf(MermaidLoadError)
    await expect(loadMermaid(false)).resolves.toBe(mermaid)
    expect(importer).toHaveBeenCalledTimes(2)
  })
})

describe('nextDiagramId', () => {
  it('counts up from mermaidSvg-1 and restarts after a reset', () => {
    expect(nextDiagramId()).toBe('mermaidSvg-1')
    expect(nextDiagramId()).toBe('mermaidSvg-2')
    __resetMermaidForTests()
    expect(nextDiagramId()).toBe('mermaidSvg-1')
  })

  it('is never a heading slug, nor are the d/i ids mermaid also removes (WR-02)', () => {
    for (let n = 0; n < 5; n += 1) {
      const id = nextDiagramId()
      for (const removed of [id, `d${id}`, `i${id}`]) {
        expect(slugify(removed)).not.toBe(removed)
        expect(removed).not.toBe(removed.toLowerCase())
      }
    }
  })
})
