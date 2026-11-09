// ТЗ codes (D-02): the browser mirror of the server's `core/tz_codes.py`, for URL params and pickers;
// the server is still the judge. A code is `TZ-{SECTION}-{NN}` with an ASCII-letter section and a
// 2-3 digit number, compared after trim + upper-case. The ASCII check runs before `toUpperCase()`:
// some non-ASCII letters upper-case into ASCII ones ("ﬁ" → "FI"), so a crafted value could
// otherwise pass as a real code. Capped at the server's 32 characters.

export const TZ_CODE_RE = /^TZ-[A-Z]+-[0-9]{2,3}$/
export const TZ_SECTION_RE = /^[A-Z]+$/

const MAX_CODE_LENGTH = 32

const isAscii = (s: string): boolean => {
  for (let i = 0; i < s.length; i += 1) {
    if (s.charCodeAt(i) > 0x7f) return false
  }
  return true
}

const normalise = (raw: string, re: RegExp): string | null => {
  const s = raw.trim()
  if (s.length > MAX_CODE_LENGTH || !isAscii(s)) return null
  const upper = s.toUpperCase()
  return re.test(upper) ? upper : null
}

/** `' tz-chat-03 '` → `'TZ-CHAT-03'`; null for anything the server would refuse. */
export const normaliseTzCode = (raw: string): string | null => normalise(raw, TZ_CODE_RE)

/** `' chat '` → `'CHAT'`; null for anything that is not an ASCII-letter section code. */
export const normaliseTzSection = (raw: string): string | null => normalise(raw, TZ_SECTION_RE)
