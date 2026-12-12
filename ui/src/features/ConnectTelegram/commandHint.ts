import { translate } from '@/shared/lib/i18n'
import type { Language } from '@/shared/const/languages'

/**
 * Phase 10 (D-16, ADR 0028): the bot answers questions; shown while Telegram is on. With group
 * privacy mode on, a bare `/who` reaches the bot in the team chat only when it posted last, so the
 * hint teaches the `/cmd@bot` form with the cached bot name, else the bot's `/` menu (review IN-08).
 * The bot name and command literals stay verbatim; only the surrounding copy is translated.
 */
export const commandHint = (botUsername: string | null, language: Language = 'en'): string => {
  if (!botUsername) {
    return translate(language, 'telegram.commandHintNoBot')
  }
  return translate(language, 'telegram.commandHint', { at: `@${botUsername}` })
}
