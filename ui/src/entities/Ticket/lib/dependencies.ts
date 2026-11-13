import { GENERIC_ERROR, errorMessage, getErrorCode, getErrorExtra, getErrorKeys } from '@/shared/api'

/** The server's cap on what one ticket needs (Phase 9; more is 422 `too_many_dependencies`). */
export const MAX_NEEDS = 30

/**
 * The `forbidden` line on the Dependencies card (UI-SPEC P19). Only a lead or a sub-lead links
 * tickets (D-01); the global `forbidden` copy stays "Only a lead can do that." for every other
 * lead-only action, so the card overrides it, as the assignee surfaces do (`ASSIGNEES_FORBIDDEN`).
 */
export const DEPENDENCIES_FORBIDDEN = 'Only a lead or a sub-lead can change dependencies.'

/** The card's `unknown_ticket_keys` line; the global one speaks of the Friday report. */
export const DEPENDENCIES_UNKNOWN =
  "Some of these tickets don't exist anymore. Reload the page and try again."

/** Any code without a line of its own. */
export const DEPENDENCIES_GENERIC = "Couldn't update dependencies. Reload the page and try again."

/** Under the disabled + Needs once a ticket needs `MAX_NEEDS` tickets. */
export const NEEDS_CAP_LINE = 'A ticket can need up to 30 other tickets.'

const isStringList = (v: unknown): v is string[] =>
  Array.isArray(v) && v.length > 0 && v.every((k) => typeof k === 'string')

/**
 * A failed add or remove as a static line plus an optional detail (UI-SPEC "Error code → copy"):
 * the loop path joined with arrows for `dependency_cycle`, the keys for `unknown_ticket_keys`.
 * The detail comes from the body's extra fields only when they are string lists, and the caller
 * renders it as React text beside the line (T-09-27); the server's `detail` is never shown.
 */
export const dependencyErrorParts = (error: unknown): { line: string; detail?: string } => {
  const code = getErrorCode(error)
  if (code === 'forbidden') return { line: DEPENDENCIES_FORBIDDEN }
  if (code === 'unknown_ticket_keys') {
    const keys = getErrorKeys(error)
    return keys.length > 0 ? { line: DEPENDENCIES_UNKNOWN, detail: keys.join(', ') } : { line: DEPENDENCIES_UNKNOWN }
  }
  const line = errorMessage(code)
  if (line === GENERIC_ERROR) return { line: DEPENDENCIES_GENERIC }
  if (code === 'dependency_cycle') {
    const { path } = getErrorExtra(error)
    if (isStringList(path)) return { line, detail: path.join(' → ') }
  }
  return { line }
}
