export const RoutePaths = {
  root: '/',
  login: '/login',
  changePassword: '/change-password',
  dashboard: '/dashboard',
  board: '/board',
  active: '/active',
  myBacklog: '/my-backlog',
  backlog: '/backlog',
  archive: '/archive',
  ticket: '/tickets/:id',
  users: '/users',
  settings: '/settings',
  health: '/health',
} as const

export const getRouteRoot = () => RoutePaths.root
export const getRouteLogin = () => RoutePaths.login
export const getRouteChangePassword = () => RoutePaths.changePassword
export const getRouteDashboard = () => RoutePaths.dashboard
export const getRouteBoard = () => RoutePaths.board
export const getRouteActive = () => RoutePaths.active
export const getRouteMyBacklog = () => RoutePaths.myBacklog
export const getRouteBacklog = () => RoutePaths.backlog
export const getRouteArchive = () => RoutePaths.archive
export const getRouteTicket = (id: number | string) => `/tickets/${id}`
export const getRouteUsers = () => RoutePaths.users
export const getRouteSettings = () => RoutePaths.settings
export const getRouteHealth = () => RoutePaths.health
