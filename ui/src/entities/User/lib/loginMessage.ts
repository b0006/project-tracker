import { APP_NAME } from '@/shared/const/app'

/**
 * The plain-text message a lead DMs to a teammate after creating or resetting their account
 * (UI-SPEC "Copied login message"). Built on demand from the reveal's component state and
 * handed straight to the clipboard; it is never stored.
 */
export const buildLoginMessage = (username: string, temporaryPassword: string) =>
  [
    `${APP_NAME}: ${window.location.origin}`,
    `Username: ${username}`,
    `Temporary password: ${temporaryPassword}`,
    "You'll be asked to set your own password after you log in.",
  ].join('\n')
