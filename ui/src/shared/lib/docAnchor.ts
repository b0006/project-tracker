/**
 * Doc anchors and doc paths: the browser port of `api/src/core/doc_outline.py` (`slug`, `Slugger`,
 * `PATH_RE`, `REPO_ROOTS`, `RESERVED_ROOTS`). Change both together: `docAnchor.cases.json` is read by pytest
 * (`test_doc_outline.py`) and by vitest (`docAnchor.test.ts`), so a drift on either side fails CI.
 *
 * The slug is github-slugger's: lowercase, drop the Unicode categories below except a space or `-`,
 * then spaces become `-`. Both ports also drop alphabetic symbols such as `Ⓐ` (GitHub keeps
 * them; Python's stdlib has no `Alphabetic` property). The slug is then cut to its first
 * `SLUG_MAX` code points (GitHub does not cut; the server's `SLUG_MAX`, R2 WR-03). Duplicates get
 * `-1`, `-2`, … after the cut, with a loop so a literal `x-1` heading never collides with a
 * generated one.
 */

/** The longest slug in code points before a duplicate suffix (`doc_outline.SLUG_MAX`). */
export const SLUG_MAX = 100

const REMOVE = /[\p{No}\p{Pd}\p{Ps}\p{Pe}\p{Pi}\p{Pf}\p{Po}\p{S}\p{Cc}\p{Cf}\p{Co}\p{Cn}\p{Z}]/gu

/** Code points, not UTF-16 units, so an astral letter is never split (Python slices the same way). */
const cut = (value: string): string =>
  value.length <= SLUG_MAX ? value : Array.from(value).slice(0, SLUG_MAX).join('')

export const slugify = (value: string): string =>
  cut(
    value
      .toLowerCase()
      .replace(REMOVE, (c) => (c === ' ' || c === '-' ? c : ''))
      .replace(/ /g, '-'),
  )

/** A slugger for one document: call it on every heading (h1-h6) in document order. */
export const createSlugger = (): ((text: string) => string) => {
  const seen = new Map<string, number>()
  return (text: string) => {
    const base = slugify(text)
    let result = base
    while (seen.has(result)) {
      const n = (seen.get(base) ?? 0) + 1
      seen.set(base, n)
      result = `${base}-${n}`
    }
    seen.set(result, 0)
    return result
  }
}

/** A doc page path: 1-4 segments of `[a-z0-9-]` (the server's `PATH_RE`, max 200 chars). */
export const DOC_PATH_RE = /^[a-z0-9-]+(\/[a-z0-9-]+){0,3}$/
export const DOC_PATH_MAX = 200

/** First path segments owned by repo docs. */
export const REPO_ROOTS = ['conventions', 'tracker', 'guides'] as const
/** The root of the generated pages (Phase 11, D-12: the DB schema page, `generated/db-schema`). */
export const GENERATED_ROOT = 'generated'
/** Roots no team page may use: mirrors `doc_outline.RESERVED_ROOTS` (11-03), so a team page can
 * never pose as a repo or a generated page. */
export const RESERVED_ROOTS = [...REPO_ROOTS, GENERATED_ROOT] as const

export const isValidDocPath = (path: string): boolean =>
  path.length <= DOC_PATH_MAX && DOC_PATH_RE.test(path)

export const isReservedDocPath = (path: string): boolean =>
  (RESERVED_ROOTS as readonly string[]).includes(path.split('/')[0] ?? '')

/** A path segment from a title: the slug, kept to `[a-z0-9-]`, dashes collapsed and trimmed. */
export const pathSlug = (title: string): string =>
  slugify(title)
    .replace(/[^a-z0-9-]/g, '')
    .replace(/-{2,}/g, '-')
    .replace(/^-+|-+$/g, '')
