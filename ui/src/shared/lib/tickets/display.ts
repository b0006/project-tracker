/** Shared ticket display helpers. */
import type { TicketPriority, TicketStatus, TicketType } from '@/entities/Ticket'

export const STATUS_COLOR: Record<TicketStatus, string> = {
  IDEA: 'default',
  BACKLOG: 'default',
  TODO: 'blue',
  IN_PROGRESS: 'gold',
  IN_REVIEW: 'purple',
  BLOCKED: 'red',
  DONE: 'green',
  WONTFIX: 'default',
}

export const PRIORITY_COLOR: Record<TicketPriority, string> = {
  LOW: 'default',
  MEDIUM: 'blue',
  HIGH: 'orange',
  URGENT: 'red',
}

export const TYPE_COLOR: Record<TicketType, string> = {
  BUG: 'red',
  FEATURE: 'green',
  TASK: 'blue',
  IDEA: 'purple',
}
