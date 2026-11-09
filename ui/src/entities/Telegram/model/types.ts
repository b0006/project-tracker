import type {
  QuietHours,
  TeamChatResponse,
  TeamChatTokenResponse,
  TelegramLinkResponse,
  TelegramMeResponse,
} from '@/shared/api'

/** `GET /telegram/me`: the caller's own Telegram status. Never carries a chat id (D-25). */
export type TelegramMe = TelegramMeResponse
/**
 * `POST /telegram/link`: a one-time 30-minute deep link (D-02). Component state only: never in
 * Redux, the RTK cache, storage or logs (UI-SPEC "Secrets in the browser").
 */
export type TelegramLink = TelegramLinkResponse
/** The server's quiet hours; `label` is the display string ("22:00–09:00 Moscow time", A19). */
export type TelegramQuietHours = QuietHours
/**
 * `GET /telegram/team-chat` (lead): the bound team chat. `chat_title` is people-written text and
 * `bound_by` a display name (or null when that account is gone); never an id (D-24, D-25).
 */
export type TeamChat = TeamChatResponse
/**
 * `POST /telegram/team-chat/token` (lead): a one-time 30-minute startgroup link and /bindchat
 * command (D-17). Component state only, like `TelegramLink`.
 */
export type TeamChatToken = TeamChatTokenResponse
