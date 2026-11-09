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
  // The roadmap phase the ticket is in (D-05), null when none. Mirrors the generated
  // `TicketResponse.phase` (`PhaseRef`); the number is the phase's current one.
  phase?: TicketPhaseRef | null
  // The ТЗ codes the ticket implements (D-10), in spec order. Mirrors the generated
  // `TicketResponse.tz_refs`.
  tz_refs?: string[]
  // The same items with their text and status, in spec order, for the ticket page ТЗ card
  // (D-14). Mirrors the generated `TicketResponse.tz_items` (`TicketTzItem`).
  tz_items?: TicketTzItem[]
}

// A ТЗ item as a ticket carries it (D-10). Mirrors the generated `TicketTzItem`.
export interface TicketTzItem {
  code: string      // TZ-CHAT-03
  section: string   // CHAT
  text: string      // Russian, as stored; render as React text
  status: string    // NOT_STARTED | IN_PROGRESS | DONE | DROPPED
}

// A ticket's phase as the ticket rows carry it (D-05). Mirrors the generated `PhaseRef`.
export interface TicketPhaseRef {
  id: number
  num: string     // '5', '5.2', '999.4'; compare with `comparePhaseNum`, never as a float
  title: string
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
  phase?: string        // a phase number ('5.2') or 'none' (D-05); mirrors `GET /tickets?phase=`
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
  // The phase to create the ticket in (D-05; logs one PHASE_CHANGE {from: null, to}). Mirrors the
  // OpenAPI `TicketCreate.phase_id`; an id that no phase has is 422 `unknown_phases`.
  phase_id?: number | null
  // The ТЗ codes to link (D-10; logs one TZ_CHANGE). Mirrors the OpenAPI `TicketCreate.tz_refs`;
  // the create form draws no control for it (UI-SPEC U22).
  tz_refs?: string[]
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
  // The phase id, null to take the ticket out of its phase (D-05). Mirrors the OpenAPI
  // `TicketPatch.phase_id`; an id that no phase has is 422 `unknown_phases`.
  phase_id?: number | null
  // The whole list of ТЗ codes, `[]` to clear (D-10). Mirrors the OpenAPI `TicketPatch.tz_refs`;
  // 422 `invalid_tz_code`, `unknown_tz_items` (`codes`) or `invalid_tz_refs` (over 30).
  tz_refs?: string[]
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
