export type { ActivityEvent, EventKind, Notification, NotificationReason } from './model/types'
export { describeEvent, KIND_LABEL, SYSTEM_ACTOR, GITHUB_ACTOR } from './lib/describeEvent'
export {
  useListNotificationsQuery,
  useUnreadCountQuery,
  useMarkReadMutation,
  useMarkAllReadMutation,
} from './api/notificationApi'
