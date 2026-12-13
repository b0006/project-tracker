import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { errorMessage, getErrorCode, getErrorExtra, getErrorKeys, hasErrorCopy } from '@/shared/api'

/** The server's cap on what one ticket needs (Phase 9; more is 422 `too_many_dependencies`). */
export const MAX_NEEDS = 30

/**
 * The `forbidden` line on the Dependencies card (UI-SPEC P19). Only a lead or a sub-lead links
 * tickets (D-01); the global `forbidden` copy stays "Only a lead can do that." for every other
 * lead-only action, so the card overrides it, as the assignee surfaces do (`assigneesForbidden`).
 */
export const dependenciesForbidden = (language: Language = 'en'): string =>
  translate(language, 'ticketDeps.forbidden')

/** The card's `unknown_ticket_keys` line; the global one speaks of the Friday report. */
export const dependenciesUnknown = (language: Language = 'en'): string =>
  translate(language, 'ticketDeps.unknown')

/** Any code without a line of its own. */
export const dependenciesGeneric = (language: Language = 'en'): string =>
  translate(language, 'ticketDeps.generic')

/** Under the disabled + Needs once a ticket needs `MAX_NEEDS` tickets. */
export const needsCapLine = (language: Language = 'en'): string =>
  translate(language, 'ticketDeps.cap')

const isStringList = (v: unknown): v is string[] =>
  Array.isArray(v) && v.length > 0 && v.every((k) => typeof k === 'string')

/**
 * A failed add or remove as a static line plus an optional detail (UI-SPEC "Error code → copy"):
 * the loop path joined with arrows for `dependency_cycle`, the keys for `unknown_ticket_keys`.
 * The card's own lines (`forbidden`, `unknown_ticket_keys`, the generic fallback) come from the
 * `ticketDeps.*` dictionary in the reader's language; the global code map supplies the rest.
 * The detail comes from the body's extra fields only when they are string lists, and the caller
 * renders it as React text beside the line (T-09-27); the server's `detail` is never shown.
 */
export const dependencyErrorParts = (
  error: unknown,
  language: Language = 'en',
): { line: string; detail?: string } => {
  const code = getErrorCode(error)
  if (code === 'forbidden') return { line: dependenciesForbidden(language) }
  if (code === 'unknown_ticket_keys') {
    const keys = getErrorKeys(error)
    return keys.length > 0
      ? { line: dependenciesUnknown(language), detail: keys.join(', ') }
      : { line: dependenciesUnknown(language) }
  }
  if (!hasErrorCopy(code)) return { line: dependenciesGeneric(language) }
  const line = errorMessage(code, language)
  if (code === 'dependency_cycle') {
    const { path } = getErrorExtra(error)
    if (isStringList(path)) return { line, detail: path.join(' → ') }
  }
  return { line }
}
