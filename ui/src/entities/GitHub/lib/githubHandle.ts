import { safeGithubUrl } from '@/shared/lib/safeGithubUrl'

/**
 * GitHub's username rule (UI-SPEC Contract 5), the same pattern as the server's
 * `github_keys.GITHUB_LOGIN_RE`: letters, numbers and single inner dashes, 1–39 characters.
 * The server stays the authority (`github_login_invalid`); this only saves a failed request.
 */
const GITHUB_LOGIN_RE = /^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/

/** The value the form sends: trimmed, with one leading `@` stripped (U16). Empty clears. */
export const normalizeGithubHandle = (raw: string | null | undefined): string =>
  (raw ?? '').trim().replace(/^@/, '')

export const isValidGithubHandle = (login: string): boolean => GITHUB_LOGIN_RE.test(login)

/**
 * `https://github.com/{login}` for a login that passes the rule and the shared link guard;
 * `null` otherwise, so the caller renders plain text (T-04-44).
 */
export const githubProfileUrl = (login: string | null | undefined): string | null =>
  login && isValidGithubHandle(login) ? safeGithubUrl(`https://github.com/${login}`) : null
