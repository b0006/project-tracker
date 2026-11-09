/** The server's lifetime of a one-time Telegram link or team-chat token (D-02, D-17): 30 minutes. */
export const ONE_TIME_LINK_TTL_MS = 30 * 60_000

/**
 * The browser-clock moment a one-time link stops working, computed once when the link arrives.
 *
 * `expiresAt` is on the server's clock. A link is always fresh when it arrives, so the server's
 * remaining time is used only when it is plausible (more than zero, at most the TTL); a browser
 * clock that disagrees with the server's falls back to the TTL from now. A skewed clock then never
 * makes a new link look expired at once, nor keeps an old one alive past its real end.
 */
export const linkDeadline = (
  expiresAt: string,
  now: number = Date.now(),
  ttlMs: number = ONE_TIME_LINK_TTL_MS,
): number => {
  const remaining = Date.parse(expiresAt) - now
  return now + (Number.isFinite(remaining) && remaining > 0 && remaining <= ttlMs ? remaining : ttlMs)
}
