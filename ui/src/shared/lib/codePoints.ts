/**
 * Text lengths the way the server counts them: Python's `len` counts code points, while
 * JavaScript's `.length` and the native `maxLength` count UTF-16 units, so an emoji is 1 there and
 * 2 here (Phase 7 R1 IN-05). The meeting title, agenda and answer reason use these.
 */

/** The number of code points in `text` (`'🙂'` is 1). */
export const codePointLength = (text: string): number => [...text].length

type Segmenter = { segment: (text: string) => Iterable<{ segment: string }> }
type SegmenterCtor = new (locale?: string, options?: { granularity: 'grapheme' }) => Segmenter

const graphemes: Segmenter | null = (() => {
  const Ctor = (Intl as unknown as { Segmenter?: SegmenterCtor }).Segmenter
  return typeof Ctor === 'function' ? new Ctor(undefined, { granularity: 'grapheme' }) : null
})()

/**
 * `text` cut to at most `max` code points, never inside a surrogate pair, and, where the browser
 * has `Intl.Segmenter`, never inside a grapheme (R2 IN-03): a ZWJ family, a skin tone or a flag
 * that would straddle the limit is dropped whole rather than left broken. Without it, code points.
 */
export const clipCodePoints = (text: string, max: number): string => {
  if (codePointLength(text) <= max) return text
  if (!graphemes) return [...text].slice(0, max).join('')
  let out = ''
  let used = 0
  for (const { segment } of graphemes.segment(text)) {
    const size = codePointLength(segment)
    if (used + size > max) break
    out += segment
    used += size
  }
  return out
}

/**
 * An AntD `count` config: a counter of code points and a hard cut at `max` (what `maxLength`
 * plus `showCount` did, by the server's count).
 */
export const codePointCount = (max: number) => ({
  show: true,
  max,
  strategy: codePointLength,
  exceedFormatter: (text: string, config: { max: number }) => clipCodePoints(text, config.max),
})
