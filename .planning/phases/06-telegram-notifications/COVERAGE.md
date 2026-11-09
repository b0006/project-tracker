# API Coverage — Telegram Bot API

> Full coverage by default. Opt-outs are explicit, reasoned decisions. Scope: the Bot API surface relevant to a notification bot that links private chats, posts to one team group and never signs anyone in. Sources: 06-CONTEXT.md (D-01..D-32 and the gate log), 06-RESEARCH.md (facts F1..F30, assumptions A1..A31).

| capability | decision | reason |
|---|---|---|
| getMe | INTEGRATE | 06-01: the worker caches `bot_username` at start and daily (D-16); a 401/404 clears it so link issuance answers 503 `telegram_unavailable`; `can_read_all_group_messages=true` logs one privacy-mode WARNING |
| getUpdates (long polling, `offset`, `timeout`, `allowed_updates`) | INTEGRATE | 06-01 / 06-03: one short poll per worker tick (`timeout=1`, A5), `allowed_updates=["message","my_chat_member"]`, offset stored in the same transaction as the bindings (D-14), offset omitted after 6 idle days (A6), 409 conflict handled |
| deleteWebhook | INTEGRATE | 06-01 / 06-03: called once per worker process (`drop_pending_updates=false`) and again after a 409, so a stale webhook never blocks polling (F7, F25) |
| setWebhook | OPT-OUT | long polling only by decision D-14; a webhook would add a public endpoint behind Cloudflare and Caddy (CONTEXT out of scope) |
| getWebhookInfo | OPT-OUT | not needed: `deleteWebhook` at start and after a 409 makes the state known without reading it |
| sendMessage (private DMs, HTML parse mode, `link_preview_options`) | INTEGRATE | 06-06 / 06-08: "needs you" DMs as one digest per chat, `parse_mode=HTML` with every user string escaped (D-08), link previews off, 429/403/401/400/5xx handled (D-12) |
| sendMessage (group and forum topic, `message_thread_id`) | INTEGRATE | 06-10: team Friday report parts in order, at least 3 s apart, into the bound group or topic (D-10, D-17, A4) |
| sendMessage (bot command replies) | INTEGRATE | 06-01 / 06-03 / 06-07: plain-text replies to `/start TOKEN`, `/stop`, `/help` and a successful team bind, sent after the poll commit, capped per tick (D-14, A14) |
| ResponseParameters `retry_after` | INTEGRATE | 06-08: a 429 holds the whole Telegram outbox for `retry_after` seconds and returns the attempt (D-12) |
| ResponseParameters `migrate_to_chat_id` | INTEGRATE | 06-07 / 06-10: the service message and the 400 answer both move the team binding to the new supergroup id (D-12, Pitfall 15) |
| Deep link `?start=` | INTEGRATE | 06-03: `POST /telegram/link` returns `https://t.me/BOT?start=TOKEN` (32-char one-time token, D-02) |
| Deep link `?startgroup=` | INTEGRATE | 06-07: `POST /telegram/team-chat/token` returns the startgroup URL and the `/bindchat@BOT TOKEN` command (D-17, A3) |
| Update `message` (private and group commands) | INTEGRATE | 06-01 / 06-03 / 06-07: `/start`, `/stop`, `/help`, `/bindchat`, migrate service messages; anything else gets the help reply in private and nothing in groups |
| Update `my_chat_member` | INTEGRATE | 06-03 / 06-07: `kicked` in a private chat unlinks the user (bot blocked, D-15); `left`/`kicked` for the team chat marks the binding broken (D-19) |
| editMessageText | OPT-OUT | not needed: a posted report is never edited; a changed report text is posted again as new messages (D-20) |
| deleteMessage | OPT-OUT | explicitly out of scope: nothing is unsent; posting is behind a preview and an explicit confirm (D-20, D-22) |
| sendDocument / sendPhoto / other media | OPT-OUT | not needed: DMs and the report are text only; attachments never leave the tracker over Telegram |
| sendChatAction | OPT-OUT | not needed: messages are sent by the worker with no live conversation to signal typing in |
| answerCallbackQuery / inline keyboards (`reply_markup`) | OPT-OUT | deferred by CONTEXT ("Inline buttons and replies from Telegram"); no inbound action beyond the bot commands |
| setMyCommands | OPT-OUT | not needed at runtime: the command list (`/start`, `/stop`, `/help`) is set once in BotFather, documented in the deploy runbook (06-14) |
| getChat | OPT-OUT | not needed: the team chat title comes from the bind message's `chat.title` (D-17); no extra call |
| leaveChat | OPT-OUT | explicitly out of scope: Disconnect keeps the bot in the chat by design (UI-SPEC copy "The bot stays in the chat until someone removes it"); the lead removes it in Telegram |
| Channel posts (`channel_post` updates, posting to a channel) | OPT-OUT | deferred by CONTEXT (needs the bot as a channel admin); the bind refuses chat type `channel` (A26) |
| Telegram Login (Login Widget, sign-in via Telegram) | OPT-OUT | Telegram sign-in dropped by the lead (CONTEXT out of scope); the bot never issues sessions, sign-in links or codes |
| MarkdownV2 parse mode | OPT-OUT | not needed: HTML mode needs three escapes instead of eighteen (RESEARCH Standard Stack, PITFALLS P11) |
| logOut / close | OPT-OUT | not needed: the bot always uses the public Bot API server; rotation is a BotFather token revoke (runbook) |
