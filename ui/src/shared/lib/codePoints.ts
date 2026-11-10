/**
 * Text lengths the way the server counts them: Python's `len` counts code points, while
 * JavaScript's `.length` and the native `maxLength` count UTF-16 units, so an emoji is 1 there and
 * 2 here (Phase 7 R1 IN-05). The meeting title, agenda and answer reason use these.
 */

/** The number of code points in `text` (`'🙂'` is 1). */
export const codePointLength = (text: string): number => [...text].length

/** `text` cut to its first `max` code points, never inside a surrogate pair. */
export const clipCodePoints = (text: string, max: number): string =>
  codePointLength(text) <= max ? text : [...text].slice(0, max).join('')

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
