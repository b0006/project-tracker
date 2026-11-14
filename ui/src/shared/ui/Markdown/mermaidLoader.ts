import type { Mermaid, MermaidConfig } from 'mermaid'

/**
 * The one way mermaid reaches the browser (D-06, D-13): a single dynamic import, so a page with no
 * ` ```mermaid ` fence never downloads it, and Vite emits it as its own chunks. The runtime never
 * arrives through a static import; only the types above do.
 *
 * Member-written text reaches mermaid (comments, tickets, dailies, team pages), so it runs in
 * `strict` mode: labels are HTML-encoded, click handlers are off and the SVG goes through mermaid's
 * own DOMPurify pass. A diagram's `%%{init}%%` directive or front matter cannot loosen any key in
 * `secure` (T-11-02).
 */

/** The largest source handed to mermaid; a longer one shows the code block (D-06, T-11-04). */
export const MERMAID_MAX_CHARS = 50_000

/** A live preview (the doc editor) re-renders at most once per this many ms (Pitfall 5). */
export const RENDER_DEBOUNCE_MS = 250

// `initialize({ secure })` replaces mermaid's default list, so its six defaults are repeated
// (RESEARCH Pitfall 3) before the six keys this app adds. `layout` and `look` are pinned too
// (review WR-04): a diagram's directive could otherwise ask for ELK (a 450 kB gzip chunk for
// every reader) or the `neo` / `handDrawn` look, which ignores the dark theme.
const SECURE_KEYS = [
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
]

/** The whole mermaid configuration for the app's light or dark theme (RESEARCH Pattern 3). */
export const mermaidConfig = (dark: boolean): MermaidConfig => ({
  startOnLoad: false, // React owns the DOM; mermaid never scans the page
  securityLevel: 'strict',
  htmlLabels: false, // the root key wins over every diagram's own setting
  suppressErrorRendering: true, // throw instead of drawing a "Syntax error" SVG
  maxTextSize: MERMAID_MAX_CHARS,
  layout: 'dagre', // 12.x defaults to ELK, a 450 kB gzip chunk (Pitfall 1)
  look: 'classic', // 12.x draws ER as `neo`, which ignores the theme (Pitfall 2)
  theme: dark ? 'dark' : 'default',
  // Natural size: the box scrolls instead of shrinking a wide diagram to fit 320 px (Pitfall 6).
  er: { useMaxWidth: false },
  flowchart: { useMaxWidth: false },
  sequence: { useMaxWidth: false },
  class: { useMaxWidth: false },
  state: { useMaxWidth: false },
  logLevel: 'fatal',
  secure: [...SECURE_KEYS],
})

const HEX = /^#([\da-f]{3,4}|[\da-f]{6}|[\da-f]{8})$/i
const RGB = /^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*[\d.]+%?\s*)?\)$/i

const channels = (color: string): [number, number, number] | null => {
  const value = color.trim()
  const hex = HEX.exec(value)?.[1]
  if (hex) {
    const full = hex.length <= 4 ? [...hex].map((c) => c + c).join('') : hex
    return [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16)) as [number, number, number]
  }
  const rgb = RGB.exec(value)
  if (!rgb) return null
  const parts = [rgb[1], rgb[2], rgb[3]].map(Number)
  return parts.every((n) => Number.isFinite(n) && n <= 255) ? (parts as [number, number, number]) : null
}

const linear = (c: number) => {
  const s = c / 255
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
}

/**
 * True when a CSS colour is dark: its relative luminance (WCAG) is under 0.5. Reads `#rgb`,
 * `#rrggbb`, `#rrggbbaa`, `rgb()` and `rgba()`; anything else counts as light. `shared/ui` may not
 * read the app's theme context, so the diagram derives dark mode from antd's container colour.
 */
export const isDarkColor = (color: string): boolean => {
  const rgb = channels(color)
  if (!rgb) return false
  const [r, g, b] = rgb.map(linear)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.5
}

/** The mermaid chunk could not be downloaded (a deploy replaced it, or the network failed). */
export class MermaidLoadError extends Error {
  constructor(cause: unknown) {
    super('mermaid could not be loaded', { cause })
    this.name = 'MermaidLoadError'
  }
}

type Importer = () => Promise<{ default: Mermaid }>

const defaultImporter: Importer = () => import('mermaid')

let importer: Importer = defaultImporter
let loading: Promise<Mermaid> | null = null
let initialisedDark: boolean | null = null
let counter = 0

/**
 * mermaid, initialised for the given theme. The import is memoised; a failed one clears the memo
 * and throws `MermaidLoadError`, so a later diagram tries again. It never reloads the page (an
 * unsaved doc edit would be lost; RESEARCH Anti-Patterns). `initialize` runs again only when the
 * theme changes.
 */
export const loadMermaid = async (dark: boolean): Promise<Mermaid> => {
  if (!loading) {
    const attempt = importer().then(
      (mod) => mod.default,
      (cause: unknown) => {
        if (loading === attempt) loading = null
        throw new MermaidLoadError(cause)
      },
    )
    loading = attempt
  }
  const mermaid = await loading
  if (initialisedDark !== dark) {
    mermaid.initialize(mermaidConfig(dark))
    initialisedDark = dark
  }
  return mermaid
}

/**
 * A page-unique id for `mermaid.render` (`mermaidSvg-<n>`); mermaid selects it as a CSS `#id`,
 * which React's generated ids would break. Before drawing, mermaid removes any element in the
 * whole document whose id is this id, `d<id>` or `i<id>`, so the id must never equal a Docs
 * heading anchor (review WR-02): slugs are lower-case, so the upper-case `S` keeps all three
 * out of the slugger's reach.
 */
export const nextDiagramId = (): string => `mermaidSvg-${++counter}`

/** Tests only: replace the dynamic import (a rejecting one simulates a failed chunk load). */
export const __setMermaidImporterForTests = (fn: Importer): void => {
  importer = fn
  loading = null
}

/** Tests only: forget the loaded module, the initialised theme and the id counter. */
export const __resetMermaidForTests = (): void => {
  importer = defaultImporter
  loading = null
  initialisedDark = null
  counter = 0
}
