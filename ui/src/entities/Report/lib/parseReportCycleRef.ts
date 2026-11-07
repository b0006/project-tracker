// `current`, `previous` or an ISO key such as `2026-W46`, in any letter case. `next` is not a
// report week (the server answers 422), so the UI never sends it.
const REPORT_REF_RE = /^(current|previous|\d{4}-W\d{2})$/i

/**
 * The `?cycle=` value of a report page, normalised the way the server reads it: missing →
 * `current`, `Previous` → `previous`, `2026-w44` → `2026-W44`; null for anything else, which the
 * page shows as an invalid week and never sends (T-03-09). Whether the week exists is still the
 * server's call (`2026-W99` passes here; there it is a 404, or a 422 `invalid_cycle_key` when it is after this week).
 */
export const parseReportCycleRef = (value: string | null): 'current' | 'previous' | string | null => {
  if (value === null) return 'current'
  if (!REPORT_REF_RE.test(value)) return null
  const lower = value.toLowerCase()
  return lower === 'current' || lower === 'previous' ? lower : value.toUpperCase()
}
