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
  docs: '/docs',
  docsPage: '/docs/*',
  roadmap: '/roadmap',
  phase: '/roadmap/:num',
  tz: '/tz',
  daily: '/daily',
  meetings: '/meetings',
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
// `password` jumps to the Change password card (the link-session banner, UI-SPEC Contract 1);
// `telegram` to the Telegram card (the team chat modal, Phase 6 UI-SPEC Contract 2); `timezone` to
// the Profile card's zone field and `meetings` to the Meetings card (Phase 7 UI-SPEC Contract 1).
export const getRouteSettings = (section?: 'password' | 'telegram' | 'timezone' | 'meetings') =>
  section ? `${RoutePaths.settings}#${section}` : RoutePaths.settings
export const getRouteHealth = () => RoutePaths.health
// The roadmap overview (D-11), for everyone.
export const getRouteRoadmap = () => RoutePaths.roadmap
// One phase, `num` as typed (`5.2`, `999.4`). Dots pass through `encodeURIComponent`; the encoding
// keeps any value to one path segment, and PhasePage still validates the param (CR-UI-01).
export const getRoutePhase = (num: string) => `${RoutePaths.roadmap}/${encodeURIComponent(num)}`
// The async daily (D-13): today's day view, a past day (`day` = YYYY-MM-DD) or one person's history
// (`user` = an id or `me`). Encoded, so a value can never add query parameters; DailyPage still
// validates both (UI-SPEC §1).
export const getRouteDaily = (opts: { day?: string; user?: string | number } = {}) => {
  const params = new URLSearchParams()
  if (opts.day) params.set('day', opts.day)
  if (opts.user !== undefined && opts.user !== '') params.set('user', String(opts.user))
  const query = params.toString()
  return `${RoutePaths.daily}${query ? `?${query}` : ''}`
}

// The meetings page (D-17; Phase 7 UI-SPEC Contract 1): the Week tab (no `view`) or the Agenda
// (`view=agenda`), the Monday of the shown week (`week` = YYYY-MM-DD) and the open occurrence
// (`occ` = `<meeting_id>:<YYYY-MM-DD>`). Built through URLSearchParams, so a value can never add
// parameters; MeetingsPage still validates every param it reads (U10).
export const getRouteMeetings = (
  opts: { view?: 'agenda'; week?: string; occ?: string } = {},
) => {
  const params = new URLSearchParams()
  if (opts.view === 'agenda') params.set('view', 'agenda')
  if (opts.week) params.set('week', opts.week)
  if (opts.occ) params.set('occ', opts.occ)
  const query = params.toString()
  return `${RoutePaths.meetings}${query ? `?${query}` : ''}`
}

// The ТЗ coverage page (05.3, D-13), for everyone, with its URL state: the scope (`all`; absent =
// required) and the Items filters. Built through URLSearchParams, so every value is encoded and
// can never add parameters (CR-UI-01); only the values given are set, booleans as `1`. The page
// still validates every param it reads. `status` is one of the four ТЗ statuses (a literal union:
// `shared` imports no entity), so a typo is a type error, not a link to the unfiltered list.
export const getRouteTz = (
  params: {
    scope?: 'all'
    section?: string
    status?: 'NOT_STARTED' | 'IN_PROGRESS' | 'DONE' | 'DROPPED'
    uncovered?: boolean
    differs?: boolean
    q?: string
    item?: string
  } = {},
) => {
  const search = new URLSearchParams()
  if (params.scope) search.set('scope', params.scope)
  if (params.section) search.set('section', params.section)
  if (params.status) search.set('status', params.status)
  if (params.uncovered) search.set('uncovered', '1')
  if (params.differs) search.set('differs', '1')
  if (params.q) search.set('q', params.q)
  if (params.item) search.set('item', params.item)
  const query = search.toString()
  return `${RoutePaths.tz}${query ? `?${query}` : ''}`
}
// The docs landing, or the search results for `q` (encoded, so a query never adds parameters).
export const getRouteDocs = (q?: string) =>
  q ? `${RoutePaths.docs}?q=${encodeURIComponent(q)}` : RoutePaths.docs
// A doc page. Path segments are already `[a-z0-9-]` (the server's PATH_RE), so the path is not
// encoded; the anchor is (Cyrillic slugs survive any paste target); `?version=` only when given.
export const getRouteDoc = (path: string, anchor?: string, version?: number) =>
  `${RoutePaths.docs}/${path}${version !== undefined ? `?version=${version}` : ''}${
    anchor ? `#${encodeURIComponent(anchor)}` : ''
  }`
// The new-page editor (05-08). `_` is outside the path alphabet, so `_new` is never a page path.
export const getRouteNewDoc = ({ path, spec }: { path?: string; spec?: string } = {}) => {
  const params = new URLSearchParams()
  if (path) params.set('path', path)
  if (spec) params.set('spec', spec)
  const query = params.toString()
  return `${RoutePaths.docs}/_new${query ? `?${query}` : ''}`
}
