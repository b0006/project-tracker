/**
 * Phase 10 (D-16, ADR 0028): the bot answers questions; shown while Telegram is on. With group
 * privacy mode on, a bare `/who` reaches the bot in the team chat only when it posted last, so the
 * hint teaches the `/cmd@bot` form with the cached bot name, else the bot's `/` menu (review IN-08).
 */
export const commandHint = (botUsername: string | null): string => {
  if (!botUsername) {
    return "In the team chat, pick a command from the bot's / menu: /t UL-123, /who, /week… — /help for all."
  }
  const at = `@${botUsername}`
  return `In the team chat: /t${at} UL-123, /who${at}, /week${at}… — /help${at} for all, or pick one from the / menu.`
}
