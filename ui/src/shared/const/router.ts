import { formatTicketKey } from '@/shared/lib/tickets/ticketKey'

export const RoutePaths = {
  root: '/',
  login: '/login',
  changePassword: '/change-password',
  dashboard: '/dashboard',
  board: '/board',
  cycles: '/cycles',
  cycle: '/cycles/:key',
  active: '/active',
  myBacklog: '/my-backlog',
  backlog: '/backlog',
  archive: '/archive',
  ticket: '/tickets/:ref',
  users: '/users',
  settings: '/settings',
  health: '/health',
} as const

export const getRouteRoot = () => RoutePaths.root
export const getRouteLogin = () => RoutePaths.login
export const getRouteChangePassword = () => RoutePaths.changePassword
export const getRouteDashboard = () => RoutePaths.dashboard
export const getRouteBoard = () => RoutePaths.board
// `key` is an ISO cycle key (`2026-W45`) or `next`; this week is plain `/cycles` (UI-SPEC U6).
// Encoded, so a key can never add path segments; CyclesPage still validates the param (CR-UI-01).
export const getRouteCycles = () => RoutePaths.cycles
export const getRouteCycle = (key: string) => `/cycles/${encodeURIComponent(key)}`
export const getRouteActive = () => RoutePaths.active
export const getRouteMyBacklog = () => RoutePaths.myBacklog
export const getRouteBacklog = () => RoutePaths.backlog
export const getRouteArchive = () => RoutePaths.archive
// A number is formatted as its key (`/tickets/UL-42`, D-05); a string (a key) passes through.
export const getRouteTicket = (ref: number | string) =>
  `/tickets/${typeof ref === 'number' ? formatTicketKey(ref) : ref}`
export const getRouteUsers = () => RoutePaths.users
export const getRouteSettings = () => RoutePaths.settings
export const getRouteHealth = () => RoutePaths.health
