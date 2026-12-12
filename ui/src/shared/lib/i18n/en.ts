/**
 * English is the source dictionary: its keys define `TranslationKey`, and `ru` must cover
 * every one of them. Keys are flat (dot-separated) so `t()` stays a trivial lookup.
 */
export const en = {
  'header.search': 'Search',
  'header.searchTickets': 'Search tickets',
  'header.settings': 'Settings',
  'header.logOut': 'Log out',
  'header.openNavigation': 'Open navigation',
  'header.accountMenu': 'Account menu for {name}',
  'nav.label': 'Navigation',
  'nav.close': 'Close navigation',
  'nav.myWork': 'My work',
  'nav.team': 'Team',
  'nav.daily': 'Daily',
  'nav.meetings': 'Meetings',
  'nav.report': 'Report',
  'nav.board': 'Board',
  'nav.cycles': 'Cycles',
  'nav.active': 'Active',
  'nav.myBacklog': 'My Backlog',
  'nav.backlog': 'Backlog',
  'nav.archive': 'Archive',
  'nav.roadmap': 'Roadmap',
  'nav.tz': 'ТЗ',
  'nav.docs': 'Docs',
  'nav.users': 'Users',
  'nav.github': 'GitHub',
  'nav.settings': 'Settings',
} as const

export type TranslationKey = keyof typeof en
