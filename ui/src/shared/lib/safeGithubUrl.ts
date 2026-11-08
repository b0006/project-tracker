/**
 * The one guard for every link to GitHub (UI-SPEC External links, T-04-52): a server URL becomes
 * a link only when it is `https:` on exactly `github.com`, with no credentials and no port.
 * Anything else (`http:`, look-alike hosts such as `github.com.evil.test`, `javascript:`,
 * protocol-relative or relative paths, empty or missing) is `null`, and the caller renders the
 * text without a link. `entities/GitHub` re-exports this; never write a second copy.
 */
export const safeGithubUrl = (url?: string | null): string | null => {
  if (!url) return null
  let parsed: URL
  try {
    parsed = new URL(url)
  } catch {
    return null
  }
  if (parsed.protocol !== 'https:' || parsed.host !== 'github.com') return null
  if (parsed.username || parsed.password) return null
  return url
}
