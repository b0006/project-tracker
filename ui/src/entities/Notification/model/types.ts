export type EventKind =
  | 'CREATE' | 'EDIT' | 'STATUS_CHANGE' | 'ASSIGNEE_CHANGE' | 'LABEL_CHANGE' | 'AREA_CHANGE'
  | 'PRIORITY_CHANGE' | 'TYPE_CHANGE' | 'COMMENT_ADD' | 'COMMENT_EDIT' | 'COMMENT_DELETE'
  | 'ATTACHMENT_ADD' | 'ATTACHMENT_DELETE' | 'CLOSE' | 'REOPEN' | 'WATCH' | 'UNWATCH'
  | 'CYCLE_CHANGE'   // payload {from, to, reason: plan | auto_add | carry_over} (D-13)

export interface ActivityEvent {
  id: number
  ticket_id: number
  ticket_key: string   // UL-42, computed by the server (D-01)
  actor_id: number | null
  kind: EventKind
  payload_json: Record<string, unknown>
  created_at: string
}

export interface Notification {
  id: number
  user_id: number
  event_id: number
  read_at: string | null
  created_at: string
  event: ActivityEvent
}
