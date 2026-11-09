// ТЗ codes (D-02): the browser mirror of the server's `core/tz_codes.py`, for URL params and pickers;
// the server is still the judge. A code is `TZ-{SECTION}-{NN}` with an ASCII-letter section and a
// 2-3 digit number, compared once stripped of ASCII spaces, tabs and line breaks and upper-cased.
// The ASCII check runs on the raw value, before stripping and `toUpperCase()`, as on the server:
// some non-ASCII letters upper-case into ASCII ones ("ﬁ" → "FI"), so a crafted value could
// otherwise pass as a real code, and a no-break, ideographic or thin space (or NEL) around a code
// is refused, never stripped (`trim()` would drop those). Capped at the server's 32 characters.

export const TZ_CODE_RE = /^TZ-[A-Z]+-[0-9]{2,3}$/
export const TZ_SECTION_RE = /^[A-Z]+$/

const MAX_CODE_LENGTH = 32

/** The server's `_ASCII_SPACE`: the only characters stripped around a code or a section. */
const ASCII_SPACE = ' \t\n\r\f\v'

const isAscii = (s: string): boolean => {
  for (let i = 0; i < s.length; i += 1) {
    if (s.charCodeAt(i) > 0x7f) return false
  }
  return true
}

const stripAsciiSpace = (s: string): string => {
  let start = 0
  let end = s.length
  while (start < end && ASCII_SPACE.includes(s[start])) start += 1
  while (end > start && ASCII_SPACE.includes(s[end - 1])) end -= 1
  return s.slice(start, end)
}

const normalise = (raw: string, re: RegExp): string | null => {
  if (!isAscii(raw)) return null
  const upper = stripAsciiSpace(raw).toUpperCase()
  if (upper.length > MAX_CODE_LENGTH) return null
  return re.test(upper) ? upper : null
}

/** `' tz-chat-03\n'` → `'TZ-CHAT-03'`; null for anything the server would refuse. */
export const normaliseTzCode = (raw: string): string | null => normalise(raw, TZ_CODE_RE)

/** `' chat '` → `'CHAT'`; null for anything that is not an ASCII-letter section code. */
export const normaliseTzSection = (raw: string): string | null => normalise(raw, TZ_SECTION_RE)
