import type { ActivityEvent } from '@/entities/Notification'
import type { Ticket } from '@/entities/Ticket'

export interface DashboardStats {
  open: number
  in_progress: number
  in_review: number
  blocked: number
  my_backlog: number
}

export interface Dashboard {
  my_open_tickets: Ticket[]
  my_watched_updates: ActivityEvent[]
  stats: DashboardStats
}
