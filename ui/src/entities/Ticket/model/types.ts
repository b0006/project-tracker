export type TicketArea = 'FRONTEND' | 'BACKEND' | 'FULLSTACK' | 'INFRA' | 'DESIGN' | 'QA' | 'DOCS' | 'TRACKER'
export type TicketStatus =
  | 'IDEA' | 'BACKLOG' | 'TODO' | 'IN_PROGRESS' | 'IN_REVIEW' | 'BLOCKED' | 'DONE' | 'WONTFIX'
export type TicketPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'
export type TicketType = 'BUG' | 'FEATURE' | 'TASK' | 'IDEA'
export type TicketView = 'active' | 'backlog' | 'archive'

export interface Ticket {
  id: number
  title: string
  body_md: string
  area: TicketArea
  status: TicketStatus
  priority: TicketPriority
  type: TicketType
  assignees: number[]   // user IDs, 0..N
  reporter_id: number
  labels: string[]
  due_date: string | null
  created_at: string
  updated_at: string
  closed_at: string | null
}

export interface TicketListResponse {
  items: Ticket[]
  total: number
  limit: number
  offset: number
}

export interface TicketListParams {
  area?: string
  status?: string
  assignee_id?: number   // filter: any ticket where this user is an assignee
  assignee?: 'me'
  reporter?: 'me'
  watcher?: 'me'
  label?: string
  type?: TicketType
  priority?: TicketPriority
  q?: string
  view?: TicketView
  order?: string
  limit?: number
  offset?: number
}

export interface TicketCreateBody {
  title: string
  body_md?: string
  area: TicketArea
  status?: TicketStatus
  priority?: TicketPriority
  type?: TicketType
  assignees?: number[]
  labels?: string[]
  due_date?: string | null
}

export interface TicketPatchBody {
  title?: string
  body_md?: string
  area?: TicketArea
  status?: TicketStatus
  priority?: TicketPriority
  type?: TicketType
  assignees?: number[]
  labels?: string[]
  due_date?: string | null
}

export interface BulkPatchItem extends TicketPatchBody {
  id: number
}

export interface BulkPatchResponse {
  updated: number
  not_found: number[]
}

export const AREAS: TicketArea[] = ['FRONTEND', 'BACKEND', 'FULLSTACK', 'INFRA', 'DESIGN', 'QA', 'DOCS', 'TRACKER']
export const STATUSES: TicketStatus[] = [
  'IDEA', 'BACKLOG', 'TODO', 'IN_PROGRESS', 'IN_REVIEW', 'BLOCKED', 'DONE', 'WONTFIX',
]
export const PRIORITIES: TicketPriority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT']
export const TYPES: TicketType[] = ['BUG', 'FEATURE', 'TASK', 'IDEA']
