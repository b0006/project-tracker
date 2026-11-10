import type { DevToolsEnhancerOptions } from '@reduxjs/toolkit'

// Fields that carry a secret anywhere in an action or in the state tree: RTK Query thunk actions
// keep the request in `meta.arg.originalArgs` and the response in `payload`, so the login and
// change-password passwords, the temporary passwords and the access / API tokens would all be
// recorded in the DevTools history otherwise. The Telegram one-time credentials ride in `url`
// (`POST /telegram/link`: `t.me/<bot>?start=<token>`), `startgroup_url` and `command`
// (`/bindchat <token>`, `POST /telegram/team-chat/token`); a plain `url` elsewhere (a PR link) is
// redacted too, which costs a development tool nothing (review round 1 WR-05). The calendar feed
// credential (`POST /calendar/feed`) rides in `url` and `webcal_url` (Phase 7 R1 WR-02).
const SECRET_KEYS = new Set([
  'password',
  'current_password',
  'new_password',
  'temporary_password',
  'access_token',
  'token',
  'url',
  'webcal_url',
  'startgroup_url',
  'command',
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
