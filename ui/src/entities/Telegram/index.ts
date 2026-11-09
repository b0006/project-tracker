import './api/cacheTags'

export type { TelegramMe, TelegramLink, TelegramQuietHours } from './model/types'
// Telegram endpoints are generated from the OpenAPI schema (tag `telegram`); the rest of the UI
// reaches them only through this barrel. Run `npm run codegen` after changing a Telegram route.
export {
  useGetTelegramMeQuery,
  useCreateTelegramLinkMutation,
  useDeleteTelegramLinkMutation,
  useSetTelegramNotifyMutation,
} from '@/shared/api'
