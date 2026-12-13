import { APP_NAME } from '@/shared/const/app'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'

/**
 * The plain-text message a lead DMs to a teammate after creating or resetting their account
 * (UI-SPEC "Copied login message"). Built on demand from the reveal's component state and
 * handed straight to the clipboard; it is never stored. The prose is language-aware (13-12);
 * the app name, the origin, the username and the one-time password stay verbatim in every
 * language — the message never reveals anything the caller's own reveal does not already show.
 */
export const buildLoginMessage = (
  username: string,
  temporaryPassword: string,
  language: Language = 'en',
) =>
  [
    `${APP_NAME}: ${window.location.origin}`,
    translate(language, 'users.loginMessageUsername', { username }),
    translate(language, 'users.loginMessageTempPassword', { password: temporaryPassword }),
    translate(language, 'users.loginMessageForceChange'),
  ].join('\n')
