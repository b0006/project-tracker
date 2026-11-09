import type { QuietHours, TelegramLinkResponse, TelegramMeResponse } from '@/shared/api'

/** `GET /telegram/me`: the caller's own Telegram status. Never carries a chat id (D-25). */
export type TelegramMe = TelegramMeResponse
/**
 * `POST /telegram/link`: a one-time 30-minute deep link (D-02). Component state only: never in
 * Redux, the RTK cache, storage or logs (UI-SPEC "Secrets in the browser").
 */
export type TelegramLink = TelegramLinkResponse
/** The server's quiet hours; `label` is the display string ("22:00–09:00 Moscow time", A19). */
export type TelegramQuietHours = QuietHours
