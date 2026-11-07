import type { DevToolsEnhancerOptions } from '@reduxjs/toolkit'

// Fields that carry a secret anywhere in an action or in the state tree: RTK Query thunk actions
// keep the request in `meta.arg.originalArgs` and the response in `payload`, so the login and
// change-password passwords, the temporary passwords and the access / API tokens would all be
// recorded in the DevTools history otherwise.
const SECRET_KEYS = new Set([
  'password',
  'current_password',
  'new_password',
  'temporary_password',
  'access_token',
  'token',
])

export const REDACTED = '[redacted]'

/** A deep copy of `value` with every secret field replaced by `[redacted]`. */
export const redactSecrets = <T>(value: T): T => {
  if (Array.isArray(value)) return value.map(redactSecrets) as T
  if (value === null || typeof value !== 'object') return value
  // Only plain objects: leave anything with its own prototype (Error, Date, Request) alone.
  const proto = Object.getPrototypeOf(value)
  if (proto !== Object.prototype && proto !== null) return value
  return Object.fromEntries(
    Object.entries(value).map(([k, v]) => [k, SECRET_KEYS.has(k) ? REDACTED : redactSecrets(v)]),
  ) as T
}

/**
 * Redux DevTools only in development builds, and even there with secrets redacted from both the
 * action history and the state snapshots (WR-UI-05). Production gets no DevTools connection.
 */
export const devToolsOptions = (isDev: boolean): DevToolsEnhancerOptions | false =>
  isDev
    ? {
        actionSanitizer: (action) => redactSecrets(action),
        stateSanitizer: (state) => redactSecrets(state),
      }
    : false
