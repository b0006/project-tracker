import type { PrSummary } from '@/shared/api'

export type TicketArea = 'FRONTEND' | 'BACKEND' | 'FULLSTACK' | 'INFRA' | 'DESIGN' | 'QA' | 'DOCS' | 'TRACKER'
export type TicketStatus =
  | 'IDEA' | 'BACKLOG' | 'TODO' | 'IN_PROGRESS' | 'IN_REVIEW' | 'BLOCKED' | 'DONE' | 'WONTFIX'
export type TicketPriority = 'LOW' | 'MEDIUM' | 'HIGH' | 'URGENT'
export type TicketType = 'BUG' | 'FEATURE' | 'TASK' | 'IDEA'
export type TicketView = 'active' | 'backlog' | 'archive'

export interface Ticket {
  id: number
  key: string           // UL-42, derived by the server from id (D-01)
  branch_name: string   // feat/UL-42-<slug>, computed by the server (D-06); the UI never builds it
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
  cycle_key: string | null   // the cycle the ticket is in now (`2026-W46`), null when none
  added_mid_cycle: boolean   // joined that cycle after it started (D-15)
  carry_count: number        // how many closes carried it over (D-16)
  // The most advanced driving PR (merged > open ready > draft > closed), null when none (D-25).
  // Shape from the generated `PrSummary` (04-07): {count, state, review, ci}.
  pr?: PrSummary | null
  // Doc links in the description and comments (D-09), resolved for the reader on single-ticket
  // reads; list rows carry []. Mirrors the generated `DocLink`.
  doc_links?: TicketDocLink[]
}

// `/docs/<path>#<anchor>` found in a ticket (D-09). `exists` is false for a missing page or
// section, and for a page hidden from the reader (D-19: then both titles are null).
export interface TicketDocLink {
  path: string
  anchor: string | null
  page_title: string | null
  section_heading: string | null
  exists: boolean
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
  cycle?: string        // current | next | none | 2026-W46 (D-23)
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

// GET /search (hand-written: the search tag is outside the codegen filter). Snippets carry FTS5
// `<b>…</b>` markers around matches and are user-authored text: render them as text, never HTML.
export interface SearchHit {
  kind: 'ticket' | 'comment'
  ticket_id: number
  ticket_key: string
  id: number            // ticket_id for a ticket hit, the comment id for a comment hit
  title: string         // the ticket title (the parent ticket's for a comment hit)
  snippet: string
  rank: number
  created_at: string
  exact: boolean        // the query named this ticket by key or number; always first (D-04)
}

export interface SearchResponse {
  items: SearchHit[]
  total: number
  limit: number
}

export const AREAS: TicketArea[] = ['FRONTEND', 'BACKEND', 'FULLSTACK', 'INFRA', 'DESIGN', 'QA', 'DOCS', 'TRACKER']
export const STATUSES: TicketStatus[] = [
  'IDEA', 'BACKLOG', 'TODO', 'IN_PROGRESS', 'IN_REVIEW', 'BLOCKED', 'DONE', 'WONTFIX',
]
export const PRIORITIES: TicketPriority[] = ['LOW', 'MEDIUM', 'HIGH', 'URGENT']
export const TYPES: TicketType[] = ['BUG', 'FEATURE', 'TASK', 'IDEA']
