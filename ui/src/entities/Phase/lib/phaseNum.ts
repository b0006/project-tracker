// Phase numbers (D-01, D-03): the browser mirror of the server's `core/phase_nums.py`. A number is
// a string of 1-4 dot-separated segments, each 0 or 1-4 digits with no leading zero ("0", "5",
// "5.2", "999.13", "1.2.3.4"). The regex is the server's bounded one, not UI-SPEC's looser mirror,
// so the client never accepts a number the server refuses. A first segment of 999 is the backlog;
// the bare root "999" is not a phase. Numbers compare by their integer segments, never as floats
// ("5.10" as a float is 5.1).

export const PHASE_NUM_RE = /^(0|[1-9][0-9]{0,3})(\.(0|[1-9][0-9]{0,3})){0,3}$/

const BACKLOG_ROOT = 999

/** True for a number the server accepts: the rule above and not the bare backlog root. */
export const isValidPhaseNum = (s: string): boolean =>
  PHASE_NUM_RE.test(s) && s !== String(BACKLOG_ROOT)

/** The integer segments of a number: the sort key, like the server's `num_key`. */
export const numKey = (num: string): number[] => num.split('.').map((part) => parseInt(part, 10))

/**
 * Orders numbers by their integer segments, segment by segment; a shorter number that is a prefix
 * of a longer one comes first ("5" < "5.0" < "5.9" < "5.10" < "10"). The server's order, so every
 * 999.x comes after every numbered phase below 999.
 */
export const comparePhaseNum = (a: string, b: string): number => {
  const ka = numKey(a)
  const kb = numKey(b)
  const n = Math.min(ka.length, kb.length)
  for (let i = 0; i < n; i += 1) {
    if (ka[i] !== kb[i]) return ka[i] - kb[i]
  }
  return ka.length - kb.length
}

/** A backlog phase is 999.x: only the first segment counts, so "998.9" and "9999" are not. */
export const isBacklogNum = (num: string): boolean => numKey(num)[0] === BACKLOG_ROOT

/** A copy of the rows in number order (the input is left alone: RTK Query data is frozen). */
export const sortByNum = <T extends { num: string }>(rows: readonly T[]): T[] =>
  [...rows].sort((a, b) => comparePhaseNum(a.num, b.num))
