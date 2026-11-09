/** The server's lifetime of a one-time Telegram link or team-chat token (D-02, D-17): 30 minutes. */
export const ONE_TIME_LINK_TTL_MS = 30 * 60_000

/** How much of a link's life the network round trip may plausibly have used: 30 seconds. */
export const ONE_TIME_LINK_SLACK_MS = 30_000

/**
 * The browser-clock moment a one-time link stops working, computed once when the link arrives.
 *
 * The server issues every link fresh, valid for the TTL from its own clock. `expiresAt` is on the
 * server's clock, so the browser cannot compare it with its own: a browser running k minutes fast
 * would read `TTL - k` and drop a valid link k minutes early. The deadline is therefore the TTL
 * measured from receipt. The server's value may only shorten it by the network latency (at most
 * `slackMs`); anything else (a skewed clock either way, an unparsable value) gives `TTL - slackMs`
 * from now. A skewed clock then never shortens a new link's life by more than the slack, nor keeps
 * it alive past its real end.
 */
export const linkDeadline = (
  expiresAt: string,
  now: number = Date.now(),
  ttlMs: number = ONE_TIME_LINK_TTL_MS,
  slackMs: number = ONE_TIME_LINK_SLACK_MS,
): number => {
  const remaining = Date.parse(expiresAt) - now
  const plausible = Number.isFinite(remaining) && remaining <= ttlMs && remaining >= ttlMs - slackMs
  return now + (plausible ? remaining : ttlMs - slackMs)
}
