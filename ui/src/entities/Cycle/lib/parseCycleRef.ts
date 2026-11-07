// `current`, `next` or an ISO key such as `2026-W46`, in any letter case.
const CYCLE_REF_RE = /^(current|next|\d{4}-W\d{2})$/i

/**
 * The cycle ref a route or link may send to `GET /cycles/{cycle}`, normalised the way the server
 * reads it (`Current` → `current`, `2026-w46` → `2026-W46`), or null for anything else. The value
 * is interpolated into the request path, so a null result must never reach the API: React Router
 * decodes `%2F`, and `/cycles/..%2Fhealth` would otherwise request `/api/v1/health` (CR-UI-01).
 * Whether the week exists is still the server's call (`2026-W99` passes here and is a 404 there).
 */
export const parseCycleRef = (value: string): string | null => {
  if (!CYCLE_REF_RE.test(value)) return null
  const lower = value.toLowerCase()
  return lower === 'current' || lower === 'next' ? lower : value.toUpperCase()
}
