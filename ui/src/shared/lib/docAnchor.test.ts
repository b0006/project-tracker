import { createElement } from 'react'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { Markdown } from '@/shared/ui/Markdown'
import cases from './docAnchor.cases.json'

// The Markdown tree renders attachment links/images (shared/ui/Markdown/AttachmentFile), which
// read the language context for their copy; the anchor slugs themselves never depend on it.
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
import {
  DOC_PATH_RE,
  SLUG_MAX,
  createSlugger,
  GENERATED_ROOT,
  isReservedDocPath,
  REPO_ROOTS,
  RESERVED_ROOTS,
  isValidDocPath,
  pathSlug,
  slugify,
} from './docAnchor'

interface AnchorCase {
  name: string
  markdown: string
  anchors: string[]
}

describe('slugify', () => {
  it.each([
    ['Data model', 'data-model'],
    ['2.5 Public API: `index.ts` (rule)', '25-public-api-indexts-rule'],
    ['1. Получите личный токен', '1-получите-личный-токен'],
    ['Пятничный отчёт', 'пятничный-отчёт'],
    ['REST mutation → service', 'rest-mutation--service'],
    ['Infra / Docker', 'infra--docker'],
    ['snake_case', 'snake_case'],
    ['Ⓐ circled', '-circled'],
  ])('%j → %j', (text, slug) => {
    expect(slugify(text)).toBe(slug)
  })
})

describe('slug length cap (R2 WR-03)', () => {
  it('cuts at SLUG_MAX code points, never inside an astral letter', () => {
    expect(SLUG_MAX).toBe(100)
    expect(slugify('word '.repeat(40))).toBe('word-'.repeat(20))
    const astral = slugify(`${'\u{1D400}'.repeat(150)}`)
    expect(Array.from(astral)).toHaveLength(SLUG_MAX)
    expect(astral).toBe('\u{1D400}'.repeat(SLUG_MAX))
  })

  it('adds the duplicate suffix after the cut', () => {
    const slug = createSlugger()
    const long = 'x'.repeat(150)
    expect([long, long].map(slug)).toEqual(['x'.repeat(100), `${'x'.repeat(100)}-1`])
  })
})

describe('createSlugger', () => {
  it('suffixes duplicates and never collides with a literal -1 heading', () => {
    const slug = createSlugger()
    expect(['A', 'A', 'A', 'A-1'].map(slug)).toEqual(['a', 'a-1', 'a-2', 'a-1-1'])
  })

  it('starts fresh for every document', () => {
    expect(createSlugger()('A')).toBe('a')
    expect(createSlugger()('A')).toBe('a')
  })
})

describe('doc paths', () => {
  it.each(['conventions', 'team/onboarding', 'a/b/c/d', 'x-1/y-2'])('%j is valid', (path) => {
    expect(isValidDocPath(path)).toBe(true)
  })

  it.each(['', 'A', 'a/', '/a', 'a//b', 'a/b/c/d/e', 'a_b', 'док', 'a'.repeat(201)])(
    '%j is invalid',
    (path) => {
      expect(isValidDocPath(path)).toBe(false)
    },
  )

  it('matches the server PATH_RE shape', () => {
    expect(DOC_PATH_RE.test('tracker/adr/0016-worker')).toBe(true)
  })

  it('reserves the repo roots only by first segment', () => {
    expect(isReservedDocPath('conventions')).toBe(true)
    expect(isReservedDocPath('tracker/adr/x')).toBe(true)
    expect(isReservedDocPath('guides/new')).toBe(true)
    expect(isReservedDocPath('team/tracker')).toBe(false)
    expect(isReservedDocPath('trackers')).toBe(false)
  })

  it('reserves the generated root like the repo roots (D-12)', () => {
    expect(isReservedDocPath('generated/db-schema')).toBe(true)
    expect(isReservedDocPath('generated')).toBe(true)
    expect(isReservedDocPath('product/db-schema')).toBe(false)
    expect(isReservedDocPath('product/generated')).toBe(false)
    expect(RESERVED_ROOTS).toEqual([...REPO_ROOTS, GENERATED_ROOT])
    expect(GENERATED_ROOT).toBe('generated')
  })

  it.each([
    ['Login flow', 'login-flow'],
    ['Вход в систему', ''],
    ['  API -- v2 (draft)  ', 'api-v2-draft'],
    ['Release 1.2: notes', 'release-12-notes'],
  ])('pathSlug(%j) → %j', (title, slug) => {
    expect(pathSlug(title)).toBe(slug)
  })
})

describe('docAnchor.cases.json: rendered heading ids equal the server anchors', () => {
  it('holds the bundled files and the edge cases', () => {
    expect((cases as AnchorCase[]).length).toBeGreaterThan(14)
  })

  it.each((cases as AnchorCase[]).map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const { container } = render(
      createElement(MemoryRouter, null, createElement(Markdown, { headingIds: true }, c.markdown)),
    )
    const ids = Array.from(container.querySelectorAll('h1, h2, h3, h4, h5, h6')).map((h) => h.id)
    expect(ids).toEqual(c.anchors)
  })
})
