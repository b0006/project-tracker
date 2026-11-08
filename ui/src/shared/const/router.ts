import { formatTicketKey } from '@/shared/lib/tickets/ticketKey'

export const RoutePaths = {
  root: '/',
  login: '/login',
  // Public sign-in and registration pages, siblings of /login (UI-SPEC Contract 1, D-25, D-27).
  signInLink: '/signin/link',
  register: '/group12',
  verifyEmail: '/verify-email',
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
  team: '/team',
  report: '/report',
  teamReport: '/report/team',
  users: '/users',
  github: '/github',
  settings: '/settings',
  health: '/health',
} as const

export const getRouteRoot = () => RoutePaths.root
export const getRouteLogin = () => RoutePaths.login
// The emailed link carries its token in the fragment, which the page reads once and clears (A12).
export const getRouteSignInLink = () => RoutePaths.signInLink
// The team's fixed registration link (D-27).
export const getRouteRegister = () => RoutePaths.register
export const getRouteVerifyEmail = () => RoutePaths.verifyEmail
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
export const getRouteTeam = () => RoutePaths.team
// `cycle` is `previous` or an ISO key (`2026-W44`); this week is plain `/report` (UI-SPEC
// Interaction Contract 1). Encoded, so a value can never add query parameters.
export const getRouteReport = (cycle?: string) =>
  cycle ? `${RoutePaths.report}?cycle=${encodeURIComponent(cycle)}` : RoutePaths.report
// The lead's team report, same `cycle` values as `getRouteReport`.
export const getRouteTeamReport = (cycle?: string) =>
  cycle ? `${RoutePaths.teamReport}?cycle=${encodeURIComponent(cycle)}` : RoutePaths.teamReport
export const getRouteUsers = () => RoutePaths.users
// The lead's GitHub status page (UI-SPEC U23); members get the RequireLead 403 in place.
export const getRouteGitHub = () => RoutePaths.github
// `password` jumps to the Change password card (the link-session banner, UI-SPEC Contract 1).
export const getRouteSettings = (section?: 'password') =>
  section ? `${RoutePaths.settings}#${section}` : RoutePaths.settings
export const getRouteHealth = () => RoutePaths.health
