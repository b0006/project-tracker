import type { UserPatchRequest } from '@/shared/api'
import type { User } from '../model/types'

// The pure email and Telegram rules, shared by the Settings contact fields (features/EditProfile)
// and the lead's Users-page tools (features/UserForm, features/UserAdminActions). They live in the
// entity because a feature never imports another feature.
// Server rules mirrored for early feedback (user_service.clean_email / clean_telegram); the
// server stays the authority and answers email_invalid / telegram_invalid under the same fields.
export const EMAIL_MAX = 320
export const EMAIL_INVALID = 'Enter a valid email address, like ivan@example.com.'
export const TELEGRAM_RE = /^[A-Za-z0-9_]{5,32}$/
export const TELEGRAM_INVALID = 'Telegram usernames use 5–32 letters, numbers or underscores.'
// The Current password field's error when the server closed the fresh-link window before the UI
// did (the server asked for the password the UI did not send; UI-SPEC "Window closed").
export const LINK_SESSION_ENDED =
  'Your sign-in link session ended. Enter your current password, or sign in by email link again.'

/** The contact part of a form that edits an account's email and Telegram. */
export interface ContactValues {
  email?: string
  telegram_handle?: string
  current_password?: string
}

type ContactPatch = Pick<UserPatchRequest, 'email' | 'telegram_handle' | 'current_password'>

/** The email as the server stores it: trimmed; blank is none. */
export const normalizeEmail = (raw: string | undefined | null): string | null => {
  const trimmed = (raw ?? '').trim()
  return trimmed === '' ? null : trimmed
}

/** The handle as the server stores it: trimmed, one leading `@` dropped; blank is none. */
export const normalizeTelegram = (raw: string | undefined | null): string | null => {
  let handle = (raw ?? '').trim()
  if (handle.startsWith('@')) handle = handle.slice(1)
  return handle === '' ? null : handle
}

/**
 * True while the typed address is a different address from the saved one, so the D-03 proof
 * applies. Letter case alone is not a different address (the server folds it too).
 */
export const emailDiffers = (typed: string | undefined | null, saved: string | undefined | null) =>
  (typed ?? '').trim().toLowerCase() !== (saved ?? '').trim().toLowerCase()

/** True when the handle (as stored, without `@`) passes the server's Telegram rule. */
export const isValidTelegram = (handle: string | null | undefined): handle is string =>
  typeof handle === 'string' && TELEGRAM_RE.test(handle)

/**
 * The changed contact fields of a form, ready for `PATCH /users/{id}`: `email` (trimmed,
 * blank → null) and `telegram_handle` (one `@` dropped, blank → null) only when they differ from
 * the saved account's values, and `current_password` only with a different address (D-03). The
 * caller merges it with any other changed fields into one request.
 */
export const contactPatch = (values: ContactValues, saved: User): ContactPatch => {
  const patch: ContactPatch = {}
  const email = normalizeEmail(values.email)
  if (email !== (saved.email ?? null)) patch.email = email
  const telegram = normalizeTelegram(values.telegram_handle)
  if (telegram !== (saved.telegram_handle ?? null)) patch.telegram_handle = telegram
  if (emailDiffers(values.email, saved.email) && values.current_password) {
    patch.current_password = values.current_password
  }
  return patch
}

/** Server codes that belong under a contact field instead of in a toast (Interaction Contract 7). */
export const CONTACT_FIELD_OF_CODE: Record<string, keyof ContactValues> = {
  email_taken: 'email',
  email_invalid: 'email',
  telegram_taken: 'telegram_handle',
  telegram_invalid: 'telegram_handle',
  invalid_current_password: 'current_password',
}
