import { translate } from '@/shared/lib/i18n'
import type { Language } from '@/shared/const/languages'
import type { WipWarning } from '@/shared/api'

/** `tickets` in English (always plural, as the server's MCP line), the Russian three forms in `ru`. */
const ticketWord = (count: number, language: Language): string => {
  if (language === 'ru') {
    const mod10 = count % 10
    const mod100 = count % 100
    if (mod10 === 1 && mod100 !== 11) return 'тикет'
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return 'тикета'
    return 'тикетов'
  }
  return 'tickets'
}

/**
 * The toast lines for the `wip_warnings` a take or a ticket PATCH answers (D-06, UI-SPEC "WIP
 * warning toast", U7). The wording mirrors `wip_service.warning_message` on the server (the MCP
 * line), plus a third-person line for another assignee. The server's order is kept: the actor
 * first, then the roster, then the review queue. Names prefer the client's users list, then the
 * server's `name`, then "a teammate". Plain strings, so a name renders as text (T-05.4-20).
 */
export const wipWarningLines = (
  warnings: readonly WipWarning[],
  meId: number | undefined,
  nameOf: (id: number) => string | undefined,
  language: Language = 'en',
): string[] =>
  warnings.map((w) => {
    if (w.kind === 'review') {
      return translate(language, 'wip.warningReview', { count: w.count, limit: w.limit })
    }
    if (w.user_id != null && w.user_id === meId) {
      return translate(language, 'wip.warningYou', {
        count: w.count,
        tickets: ticketWord(w.count, language),
        limit: w.limit,
      })
    }
    const name =
      (w.user_id != null ? nameOf(w.user_id) : undefined) ??
      w.name ??
      translate(language, 'wip.teammateFallback')
    return translate(language, 'wip.warningOther', {
      name,
      count: w.count,
      tickets: ticketWord(w.count, language),
      limit: w.limit,
    })
  })
