/**
 * Ticket keys, the UI mirror of `api/src/core/ticket_keys.py` (D-01, D-02).
 *
 * A key is `UL-{id}`, derived from the ticket id and never stored. `parseTicketRef` accepts the
 * same refs as the backend parser (`UL-42`, `ul-42`, ` UL-42 `, `42`, `#42`, the number 42):
 * ASCII digits only, 1–9 of them, and greater than 0. Anything else returns null, so the caller
 * can show the invalid-ref copy without sending a request.
 *
 * Import-free on purpose: `shared/ui/Markdown` uses it, and `entities/Ticket` re-exports it.
 * The UI prefers the server's `key` field; `formatTicketKey` is only the fallback for payloads
 * that carry an id and no key.
 */

export const TICKET_KEY_PREFIX = 'UL'

const MAX_ID = 999_999_999
const REF_RE = /^(?:UL-|#)?([0-9]{1,9})$/i

export const formatTicketKey = (id: number): string => `${TICKET_KEY_PREFIX}-${id}`

export const parseTicketRef = (value: string | number): number | null => {
  let n: number
  if (typeof value === 'number') {
    n = value
  } else if (typeof value === 'string') {
    const m = REF_RE.exec(value.trim())
    if (!m) return null
    n = Number(m[1])
  } else {
    return null
  }
  return Number.isInteger(n) && n >= 1 && n <= MAX_ID ? n : null
}
