import type { ReactNode } from 'react'
import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { theme } from 'antd'
import { Provider } from 'react-redux'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { TeamPr } from '@/entities/GitHub'
import type { StuckTicket, TeamPerson, TeamTicket } from '@/entities/Team'
import { authReducer, setUser, type User } from '@/entities/User'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { PersonCard, SpecProgressPanel, StuckPanel, WaitingForReviewPanel } from './index'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

// A GitHub tag by the text a screen reader reads (its visually hidden meaning, ui1 WR-03).
const tagNamed = (scope: Pick<typeof screen, 'getByText'>, name: string) =>
  scope.getByText(name, { selector: '[data-visually-hidden]' }).closest('.ant-tag') as HTMLElement

const ticket = (id: number, title: string, over: Partial<TeamTicket> = {}): TeamTicket => ({
  id,
  key: `UL-${id}`,
  title,
  status: 'IN_PROGRESS',
  priority: 'MEDIUM',
  stuck_days: null,
  ...over,
})

const person = (over: Partial<TeamPerson> = {}): TeamPerson => ({
  id: 2,
  username: 'anna',
  name: 'Anna',
  avatar_color: null,
  current: [],
  in_review: [],
  blocked: [],
  last_active_on: '2026-11-12',
  free: false,
  suggested_next: null,
  open_prs: [],
  wip: { count: 0, limit: 1, over: false },
  daily: { posted: false, posted_at: null, on_time: null },
  ...over,
})

const TODAY = '2026-11-12'

// AntD's Card and Tag measure themselves; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const renderIn = (ui: ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe('PersonCard', () => {
  it('shows a lime outlined Free tag and the suggested next ticket', () => {
    renderIn(
      <PersonCard
        person={person({ free: true, suggested_next: ticket(31, 'Fix the login page', { status: 'TODO' }) })}
        today={TODAY}
        isMe={false}
      />,
    )
    const free = screen.getByText('Free').closest('.ant-tag')
    expect(free).toHaveClass('ant-tag-lime')
    expect(free).toHaveClass('ant-tag-outlined')
    expect(screen.getByText('Suggested next:')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Fix the login page' })).toHaveAttribute(
      'href',
      '/tickets/UL-31',
    )
  })

  it('renders the take slot on my own Free card', () => {
    renderIn(
      <PersonCard
        person={person({ free: true, suggested_next: ticket(31, 'Fix the login page') })}
        today={TODAY}
        isMe
        renderTake={(t) => <button type="button">{`Take ${t.key}`}</button>}
      />,
    )
    expect(screen.getByRole('button', { name: 'Take UL-31' })).toBeInTheDocument()
  })

  it("shows another person's suggestion without any button", () => {
    renderIn(
      <PersonCard
        person={person({ free: true, suggested_next: ticket(31, 'Fix the login page') })}
        today={TODAY}
        isMe={false}
      />,
    )
    expect(screen.getByRole('link', { name: 'Fix the login page' })).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('says nothing is unassigned when a Free person has no suggestion', () => {
    renderIn(<PersonCard person={person({ free: true })} today={TODAY} isMe={false} />)
    expect(screen.getByText('Free')).toBeInTheDocument()
    expect(screen.getByText('Nothing unassigned in this cycle right now.')).toBeInTheDocument()
  })

  it('shows no Free tag and no suggestion for a busy person', () => {
    renderIn(
      <PersonCard person={person({ current: [ticket(11, 'Login page')] })} today={TODAY} isMe={false} />,
    )
    expect(screen.queryByText('Free')).not.toBeInTheDocument()
    expect(screen.queryByText('Suggested next:')).not.toBeInTheDocument()
    expect(screen.queryByText('Nothing unassigned in this cycle right now.')).not.toBeInTheDocument()
  })

  it('flags a stuck ticket on its row and never on the person', () => {
    renderIn(
      <PersonCard
        person={person({
          current: [ticket(11, 'Login page', { stuck_days: 5 }), ticket(12, 'Search API')],
        })}
        today={TODAY}
        isMe={false}
      />,
    )
    const tags = screen.getAllByLabelText('No status change for 5 days')
    expect(tags).toHaveLength(1)
    expect(tags[0]).toHaveTextContent('Stuck · 5 days')
    // The tag sits in the ticket's row, next to its title, not in the header with the name.
    const row = screen.getByRole('link', { name: 'Login page' }).parentElement as HTMLElement
    expect(within(row).getByText('Stuck · 5 days')).toBeInTheDocument()
    const header = screen.getByText('@anna').closest('div') as HTMLElement
    expect(within(header).queryByText(/Stuck/)).not.toBeInTheDocument()
  })

  describe('stuck reasons on ticket rows (D-14, U30)', () => {
    const OLYA_YESTERDAY = { user_id: 5, user_name: 'Olya', day: '2026-11-11' }
    const rowOf = (title: string) =>
      screen.getByRole('link', { name: title }).parentElement as HTMLElement

    it('shows only the Stuck tag for the age reason', () => {
      renderIn(
        <PersonCard
          person={person({
            current: [ticket(11, 'Login page', { stuck_days: 4, reasons: ['age'], daily_blocker: null })],
          })}
          today={TODAY}
          isMe={false}
        />,
      )
      const row = rowOf('Login page')
      expect(within(row).getByText('Stuck · 4 days')).toBeInTheDocument()
      expect(within(row).queryByText('Daily blocker')).not.toBeInTheDocument()
    })

    it('shows only the Daily blocker tag, with who named it and when, for a blocker-only row', async () => {
      renderIn(
        <PersonCard
          person={person({
            blocked: [
              ticket(13, 'Payments API', {
                status: 'BLOCKED',
                stuck_days: null,
                reasons: ['daily_blocker'],
                daily_blocker: OLYA_YESTERDAY,
              }),
            ],
          })}
          today={TODAY}
          isMe={false}
        />,
      )
      const row = rowOf('Payments API')
      const tag = within(row).getByRole('img', { name: "Named as a blocker in Olya's daily yesterday" })
      expect(tag).toHaveTextContent('Daily blocker')
      expect(tag).toHaveClass('ant-tag-volcano')
      expect(within(row).queryByText(/Stuck ·/)).not.toBeInTheDocument()
      fireEvent.mouseEnter(tag)
      expect(
        await screen.findByText("Named as a blocker in Olya's daily yesterday."),
      ).toBeInTheDocument()
    })

    it('hides the Stuck tag on a blocker-only row even when stuck_days is set', () => {
      renderIn(
        <PersonCard
          person={person({
            current: [
              ticket(14, 'Search API', {
                stuck_days: 1,
                reasons: ['daily_blocker'],
                daily_blocker: OLYA_YESTERDAY,
              }),
            ],
          })}
          today={TODAY}
          isMe={false}
        />,
      )
      const row = rowOf('Search API')
      expect(within(row).queryByText(/Stuck ·/)).not.toBeInTheDocument()
      expect(within(row).getByText('Daily blocker')).toBeInTheDocument()
    })

    it('shows both tags when a row has both reasons', () => {
      renderIn(
        <PersonCard
          person={person({
            current: [
              ticket(15, 'Old migration', {
                stuck_days: 6,
                reasons: ['age', 'daily_blocker'],
                daily_blocker: { ...OLYA_YESTERDAY, day: TODAY },
              }),
            ],
          })}
          today={TODAY}
          isMe={false}
        />,
      )
      const row = rowOf('Old migration')
      expect(within(row).getByText('Stuck · 6 days')).toBeInTheDocument()
      expect(
        within(row).getByRole('img', { name: "Named as a blocker in Olya's daily today" }),
      ).toBeInTheDocument()
    })

    it('keeps the Stuck tag for a server without reasons', () => {
      renderIn(
        <PersonCard
          person={person({ current: [ticket(16, 'Legacy row', { stuck_days: 3 })] })}
          today={TODAY}
          isMe={false}
        />,
      )
      expect(within(rowOf('Legacy row')).getByText('Stuck · 3 days')).toBeInTheDocument()
    })

    it('flags the suggested next ticket of a free person too', () => {
      renderIn(
        <PersonCard
          person={person({
            free: true,
            suggested_next: ticket(17, 'Named in a daily', {
              status: 'TODO',
              reasons: ['daily_blocker'],
              daily_blocker: OLYA_YESTERDAY,
            }),
          })}
          today={TODAY}
          isMe={false}
        />,
      )
      expect(within(rowOf('Named in a daily')).getByText('Daily blocker')).toBeInTheDocument()
    })
  })

  it('labels a free person Free and nothing else: no inactivity wording', () => {
    renderIn(<PersonCard person={person({ free: true })} today={TODAY} isMe={false} />)
    const tags = Array.from(document.querySelectorAll('.ant-tag')).map((t) => t.textContent)
    expect(tags).toEqual(['Free'])
    expect(document.body.textContent).not.toMatch(/inactive|not working/i)
  })
})

const openPr = (number: number, title: string, over: Partial<TeamPr> = {}): TeamPr => ({
  repo: 'ulbi-project-group-12/project-tracker',
  repo_name: 'project-tracker',
  number,
  title,
  url: `https://github.com/ulbi-project-group-12/project-tracker/pull/${number}`,
  state: 'open',
  review_state: 'review_required',
  ci_state: 'none',
  head_ref: `feat/UL-${number}-x`,
  ticket_keys: [`UL-${number}`],
  author: { login: 'anna-dev', name: 'Anna', user_id: 2 },
  waiting_days: null,
  requested_on: null,
  updated_at: '2026-11-12T10:00:00Z',
  ...over,
})

describe('PersonCard: WIP tags (D-07, D-01c, UI-SPEC U10)', () => {
  const OVER = 'Over WIP: 2 tickets in progress or blocked; the limit is 1. Taking more still works.'
  const LIMIT = 'A lead set a personal WIP limit of 2 (team limit 1).'

  it('marks a person over WIP with the red tag in the name row, after You and Free', () => {
    renderIn(
      <PersonCard
        person={person({ free: true, wip: { count: 2, limit: 1, over: true } })}
        today={TODAY}
        isMe
        personalLimit={{ limit: 2, teamLimit: 1 }}
      />,
    )
    const over = screen.getByRole('img', { name: OVER })
    expect(over).toHaveTextContent('Over WIP · 2/1')
    const limit = screen.getByRole('img', { name: LIMIT })
    const row = over.parentElement as HTMLElement
    // One wrapping row with the name: name, You, Free, Over WIP, limit N.
    expect(row).toHaveClass('ant-flex-wrap-wrap')
    expect(Array.from(row.children).map((c) => c.textContent)).toEqual([
      'Anna',
      'You',
      'Free',
      'Over WIP · 2/1',
      'limit 2',
    ])
    expect(limit.parentElement).toBe(row)
  })

  it('shows no Over WIP tag and no count for a person within the limit', () => {
    renderIn(
      <PersonCard
        person={person({ current: [ticket(11, 'Login page')], wip: { count: 1, limit: 1, over: false } })}
        today={TODAY}
        isMe={false}
      />,
    )
    expect(screen.queryByText(/Over WIP/)).not.toBeInTheDocument()
    expect(screen.queryByText('1/1')).not.toBeInTheDocument()
    expect(screen.queryByText(/^limit /)).not.toBeInTheDocument()
  })

  it('shows the limit marker only when the page passes a personal limit', () => {
    renderIn(
      <PersonCard person={person()} today={TODAY} isMe={false} personalLimit={{ limit: 2, teamLimit: 1 }} />,
    )
    expect(screen.getByRole('img', { name: LIMIT })).toHaveTextContent('limit 2')
    expect(screen.queryByText(/Over WIP/)).not.toBeInTheDocument()
  })

  it('keeps Take enabled on my card while I am over (soft, D-07)', () => {
    renderIn(
      <PersonCard
        person={person({
          free: true,
          suggested_next: ticket(31, 'Fix the login page'),
          wip: { count: 2, limit: 1, over: true },
        })}
        today={TODAY}
        isMe
        renderTake={(t) => <button type="button">{`Take ${t.key}`}</button>}
      />,
    )
    expect(screen.getByRole('img', { name: OVER })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Take UL-31' })).toBeEnabled()
  })
})

describe('PersonCard: the daily line (D-11, D-13, UI-SPEC U11)', () => {
  const token = theme.getDesignToken()
  // Thursday Nov 12 (a weekday) and Saturday Nov 14, both due 13:00 Moscow = 10:00 UTC.
  const THURSDAY = { day: '2026-11-12', tz: 'Europe/Moscow', due_at: '2026-11-12T10:00:00Z' }
  const SATURDAY = { day: '2026-11-14', tz: 'Europe/Moscow', due_at: '2026-11-14T10:00:00Z' }
  const POSTED = { posted: true, posted_at: '2026-11-12T07:42:00Z', on_time: true }

  const at = (iso: string) => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(iso))
  }
  afterEach(() => {
    vi.useRealTimers()
  })

  /** The daily line (DailyStatusLine's root). */
  const dailyLine = () => {
    const line = document.querySelector<HTMLElement>('[data-daily-line]')
    if (!line) throw new Error('no daily line')
    return line
  }

  it('says posted 10:42 in team time with a green check, the time linking to the post', () => {
    at('2026-11-12T08:00:00Z')
    renderIn(
      <PersonCard person={person({ daily: POSTED })} today={TODAY} isMe={false} teamDaily={THURSDAY} />,
    )
    const line = dailyLine()
    expect(line).toHaveTextContent('Daily · posted 10:42')
    const link = within(line).getByRole('link', { name: 'posted 10:42' })
    expect(link).toHaveAttribute('href', '/daily#daily-2')
    const check = line.querySelector('.anticon-check-circle') as HTMLElement
    expect(check).not.toBeNull()
    expect(check).toHaveStyle({ color: token.colorSuccess })
    // Hidden from screen readers (UI-SPEC §12): the line reads "Daily · posted 10:42".
    expect(check).toHaveAttribute('aria-hidden', 'true')
    expect(within(line).queryByRole('img')).not.toBeInTheDocument()
    expect(line).toHaveStyle({ fontSize: `${token.fontSizeSM}px` })
  })

  it('shows the time in the team zone, not the browser zone', () => {
    at('2026-11-12T08:00:00Z')
    renderIn(
      <PersonCard
        person={person({ daily: { posted: true, posted_at: '2026-11-12T07:42:00Z', on_time: true } })}
        today={TODAY}
        isMe={false}
        teamDaily={{ ...THURSDAY, tz: 'America/New_York' }}
      />,
    )
    expect(dailyLine()).toHaveTextContent('Daily · posted 02:42')
  })

  it('says not posted yet in secondary text before the due time', () => {
    at('2026-11-12T09:59:00Z')
    renderIn(<PersonCard person={person()} today={TODAY} isMe={false} teamDaily={THURSDAY} />)
    const line = dailyLine()
    expect(line).toHaveTextContent(/^Daily · not posted yet$/)
    expect(line).toHaveStyle({ color: token.colorTextSecondary })
    expect(within(line).queryByRole('link')).not.toBeInTheDocument()
  })

  it('turns warning after the due time on a weekday, and never says late', () => {
    at('2026-11-12T10:00:00Z')
    renderIn(<PersonCard person={person()} today={TODAY} isMe={false} teamDaily={THURSDAY} />)
    const line = dailyLine()
    expect(line).toHaveTextContent(/^Daily · not posted yet$/)
    expect(line).toHaveStyle({ color: token.colorWarningText })
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('stays secondary at the weekend, even after the due time', () => {
    at('2026-11-14T15:00:00Z')
    renderIn(<PersonCard person={person()} today="2026-11-14" isMe={false} teamDaily={SATURDAY} />)
    const line = dailyLine()
    expect(line).toHaveTextContent(/^Daily · not posted yet$/)
    expect(line).toHaveStyle({ color: token.colorTextSecondary })
  })

  it('a post after the due time is just posted, never late', () => {
    at('2026-11-12T12:00:00Z')
    renderIn(
      <PersonCard
        person={person({ daily: { posted: true, posted_at: '2026-11-12T11:05:00Z', on_time: false } })}
        today={TODAY}
        isMe={false}
        teamDaily={THURSDAY}
      />,
    )
    expect(dailyLine()).toHaveTextContent(/^Daily · posted 14:05$/)
    expect(screen.queryByText(/late/i)).not.toBeInTheDocument()
  })

  it('sits last in the header block, after the last active line, and wraps', () => {
    at('2026-11-12T08:00:00Z')
    renderIn(
      <PersonCard
        person={person({ current: [ticket(11, 'Login page')] })}
        today={TODAY}
        isMe={false}
        teamDaily={THURSDAY}
      />,
    )
    const line = dailyLine()
    const active = screen.getByText('Active today')
    const group = screen.getByText('In progress')
    expect(active.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(line.compareDocumentPosition(group) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(line).not.toHaveStyle({ whiteSpace: 'nowrap' })
  })

  it('shows no daily line without the team daily block (a server before 5.4)', () => {
    renderIn(<PersonCard person={person()} today={TODAY} isMe={false} />)
    expect(screen.queryByText(/Daily · /)).not.toBeInTheDocument()
  })
})

describe('PersonCard: Open PRs (D-26, U10)', () => {
  it('has no Open PRs group and no empty header when the person has no open PRs', () => {
    renderIn(
      <PersonCard person={person({ current: [ticket(11, 'Login page')] })} today={TODAY} isMe={false} />,
    )
    expect(screen.queryByText('Open PRs')).not.toBeInTheDocument()
  })

  it('lists open PRs after Blocked, in server order, with compact state, keys and only the action tags', () => {
    renderIn(
      <PersonCard
        person={person({
          blocked: [ticket(13, 'Waiting on design', { status: 'BLOCKED' })],
          open_prs: [
            openPr(52, 'Zeta search', {
              state: 'draft',
              ticket_keys: ['UL-52', 'UL-53'],
              review_state: 'approved',
              ci_state: 'success',
            }),
            openPr(51, 'Alpha login', { review_state: 'changes_requested', ci_state: 'failure' }),
          ],
        })}
        today={TODAY}
        isMe={false}
      />,
    )
    const label = screen.getByText('Open PRs')
    const blocked = screen.getByText('Blocked')
    expect(blocked.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    const titles = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('target') === '_blank')
      .map((a) => a.textContent)
    expect(titles).toEqual(['Zeta search', 'Alpha login'])

    expect(tagNamed(screen, 'Pull request: draft')).toHaveTextContent('Draft')
    expect(tagNamed(screen, 'Pull request: open')).toHaveTextContent('Open')
    // One TicketKey per linked ticket, linking into the app.
    expect(screen.getByRole('link', { name: 'UL-52' })).toHaveAttribute('href', '/tickets/UL-52')
    expect(screen.getByRole('link', { name: 'UL-53' })).toHaveAttribute('href', '/tickets/UL-53')
    // Only the tags that need action: no Approved, no CI passed.
    expect(screen.getByText('Changes requested')).toBeInTheDocument()
    expect(screen.getByText('CI failing')).toBeInTheDocument()
    expect(screen.queryByText('Approved')).not.toBeInTheDocument()
    expect(screen.queryByText('CI passed')).not.toBeInTheDocument()
    expect(screen.queryByText('Review needed')).not.toBeInTheDocument()
  })

  it('never puts a PR count next to the person', () => {
    renderIn(
      <PersonCard
        person={person({ open_prs: [openPr(51, 'Alpha login'), openPr(52, 'Beta search')] })}
        today={TODAY}
        isMe={false}
      />,
    )
    const header = screen.getByText('@anna').closest('div') as HTMLElement
    expect(header.textContent).not.toMatch(/\d/)
    expect(screen.getByText('Open PRs').textContent).toBe('Open PRs')
  })
})

const stuck = (id: number, title: string, over: Partial<StuckTicket> = {}): StuckTicket => ({
  id,
  key: `UL-${id}`,
  title,
  status: 'IN_PROGRESS',
  assignees: [{ username: 'anna', name: 'Anna' }],
  stuck_days: 5,
  last_status_change_on: '2026-11-07',
  ...over,
})

describe('StuckPanel', () => {
  it("lists the server's stuck tickets in order with status, owners and the quiet time", () => {
    renderIn(
      <StuckPanel
        items={[
          stuck(20, 'Old migration', { stuck_days: 9, status: 'BLOCKED' }),
          stuck(21, 'Search API', { stuck_days: 1, assignees: [] }),
        ]}
        stuckAfterDays={3}
      />,
    )
    expect(screen.getByText('Stuck')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Tickets in progress, in review or blocked with no status change for 3 days or more, and open tickets named as a blocker in a daily since yesterday. Oldest first.',
      ),
    ).toBeInTheDocument()
    const links = screen.getAllByRole('link').map((a) => a.textContent)
    expect(links).toEqual(['Old migration', 'Search API'])
    expect(screen.getByText('BLOCKED')).toBeInTheDocument()
    expect(screen.getByText('No status change for 9 days')).toBeInTheDocument()
    expect(screen.getByText('No status change for 1 day')).toBeInTheDocument()
    expect(screen.getByText('Unassigned')).toBeInTheDocument()
    expect(screen.getByLabelText('Anna')).toBeInTheDocument()
  })

  it('says nothing is stuck with the N from the server', () => {
    renderIn(<StuckPanel items={[]} stuckAfterDays={4} />)
    expect(
      screen.getByText(
        'Nothing is stuck. Every ticket in progress, in review or blocked changed status in the last 4 days, and no daily since yesterday names an open ticket as a blocker.',
      ),
    ).toBeInTheDocument()
  })

  it('shows a ticket named as a blocker in a daily with who named it, without an age line (D-14)', () => {
    renderIn(
      <StuckPanel
        items={[
          stuck(30, 'Payments API', {
            stuck_days: 1,
            status: 'TODO',
            reasons: ['daily_blocker'],
            daily_blocker: { user_id: 5, user_name: 'Olya', day: '2026-11-12' },
          }),
        ]}
        stuckAfterDays={3}
        today="2026-11-12"
      />,
    )
    const row = screen.getByRole('link', { name: 'Payments API' }).closest('div') as HTMLElement
    expect(within(row).getByText("Blocker in Olya's daily · today")).toBeInTheDocument()
    expect(within(row).queryByText(/No status change/)).not.toBeInTheDocument()
    // The meta line says it; the Daily blocker tag is for person cards and My work (UI-SPEC).
    expect(within(row).queryByText('Daily blocker')).not.toBeInTheDocument()
  })

  it('keeps the age line and adds the blocker line when a row has both reasons', () => {
    renderIn(
      <StuckPanel
        items={[
          stuck(31, 'Old migration', {
            stuck_days: 6,
            reasons: ['age', 'daily_blocker'],
            daily_blocker: { user_id: 5, user_name: 'Olya', day: '2026-11-11' },
          }),
          stuck(32, 'Search API', { stuck_days: 4, reasons: ['age'], daily_blocker: null }),
        ]}
        stuckAfterDays={3}
        today="2026-11-12"
      />,
    )
    const both = screen.getByRole('link', { name: 'Old migration' }).closest('div') as HTMLElement
    expect(within(both).getByText('No status change for 6 days')).toBeInTheDocument()
    expect(within(both).getByText("Blocker in Olya's daily · yesterday")).toBeInTheDocument()
    const age = screen.getByRole('link', { name: 'Search API' }).closest('div') as HTMLElement
    expect(within(age).getByText('No status change for 4 days')).toBeInTheDocument()
    expect(within(age).queryByText(/Blocker in/)).not.toBeInTheDocument()
    expect(within(age).queryByText('Daily blocker')).not.toBeInTheDocument()
  })
})

describe('WaitingForReviewPanel (D-26, U11)', () => {
  it('lists ready PRs in server order with keys, author and the waiting age from the server', () => {
    renderIn(
      <WaitingForReviewPanel
        items={[
          openPr(40, 'Oldest PR', { waiting_days: 3, author: { login: 'ghost-dev', name: null, user_id: null } }),
          openPr(41, 'Yesterday PR', { waiting_days: 1 }),
          openPr(42, 'Fresh PR', { waiting_days: 0 }),
        ]}
      />,
    )
    expect(screen.getByText('Waiting for review')).toBeInTheDocument()
    expect(
      screen.getByText('Ready pull requests that nobody has approved yet. Oldest first.'),
    ).toBeInTheDocument()
    const titles = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('target') === '_blank')
      .map((a) => a.textContent)
    expect(titles).toEqual(['Oldest PR', 'Yesterday PR', 'Fresh PR'])
    expect(screen.getByText('Waiting 3 days')).toBeInTheDocument()
    expect(screen.getByText('Waiting 1 day')).toBeInTheDocument()
    expect(screen.getByText('Waiting since today')).toBeInTheDocument()
    expect(screen.getByText('project-tracker#40')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'UL-40' })).toHaveAttribute('href', '/tickets/UL-40')
    expect(screen.getByText('@ghost-dev')).toBeInTheDocument()
  })

  it('says no pull requests are waiting when the list is empty', () => {
    renderIn(<WaitingForReviewPanel items={[]} />)
    expect(screen.getByText('No pull requests are waiting for review.')).toBeInTheDocument()
  })

  it('keeps a markup title as text and a 200-character title on one line', () => {
    const long = 'B'.repeat(200)
    const { container } = renderIn(
      <WaitingForReviewPanel
        items={[
          openPr(43, '<img src=x onerror=alert(1)>', { waiting_days: 2 }),
          openPr(44, long, { waiting_days: 2 }),
        ]}
      />,
    )
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(screen.getByText(long)).toHaveStyle({ whiteSpace: 'nowrap', textOverflow: 'ellipsis' })
  })
})

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

describe('SpecProgressPanel', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  const renderPanel = (role?: 'lead' | 'member') => {
    const store = configureStore({
      reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
      middleware: (gDM) => gDM().concat(rtkApi.middleware),
    })
    if (role) {
      store.dispatch(
        setUser({
          id: 1,
          username: 'me',
          name: 'Me',
          role,
          is_active: true,
          must_change_password: false,
          avatar_color: null,
        } as User),
      )
    }
    return render(
      <Provider store={store}>
        <MemoryRouter>
          <SpecProgressPanel />
        </MemoryRouter>
      </Provider>,
    )
  }

  it('lists open specs as returned, then closed ones, each linking to the board filter', async () => {
    fetchMock.mockResolvedValue(
      json(200, {
        items: [
          { label: 'spec:login', closed: 3, total: 7 },
          { label: 'spec:search', closed: 1, total: 2 },
          { label: 'spec:done', closed: 4, total: 4 },
        ],
      }),
    )
    renderPanel()
    expect(await screen.findByText('3 / 7 closed')).toBeInTheDocument()
    expect(screen.getByText('Specs')).toBeInTheDocument()
    const labels = screen.getAllByRole('link').map((a) => a.textContent)
    expect(labels).toEqual(['spec:login', 'spec:search', 'spec:done'])
    expect(screen.getByRole('link', { name: 'spec:login' })).toHaveAttribute(
      'href',
      '/board?label=spec%3Alogin',
    )
    expect(screen.getByLabelText('spec:login: 3 of 7 closed')).toBeInTheDocument()
    // UI2-WR-05: the spoken value is the count, not the fill percentage.
    expect(screen.getByLabelText('spec:login: 3 of 7 closed')).toHaveAttribute('aria-valuetext', '3 of 7 closed')
    expect(screen.getByText('1 / 2 closed')).toBeInTheDocument()
    // A fully closed spec says so instead of the count, in secondary text.
    const allClosed = screen.getByText('All closed')
    expect(allClosed).toHaveClass('ant-typography-secondary')
    expect(screen.queryByText('4 / 4 closed')).not.toBeInTheDocument()
    expect(document.body.textContent).not.toContain('%')
  })

  it('explains how to start following a spec when there are none', async () => {
    fetchMock.mockResolvedValue(json(200, { items: [] }))
    renderPanel()
    expect(
      await screen.findByText(
        'No spec labels yet. Add a label like spec:login to tickets or a doc page to follow a spec here.',
      ),
    ).toBeInTheDocument()
  })

  const loginDoc = { path: 'product/login', title: 'Вход в систему', kind: 'page', status: null }

  it('links a spec to its first architecture page, named by spec and page', async () => {
    fetchMock.mockResolvedValue(
      json(200, {
        items: [
          {
            label: 'spec:login',
            closed: 1,
            total: 3,
            docs: [loginDoc, { path: 'product/login-adr', title: 'ADR', kind: 'adr', status: 'accepted' }],
          },
        ],
      }),
    )
    renderPanel('member')
    const link = await screen.findByRole('link', { name: 'Architecture for spec:login: Вход в систему' })
    expect(link).toHaveTextContent('Architecture →')
    expect(link).toHaveAttribute('href', '/docs/product/login')
    expect(link).toHaveAttribute('title', 'Вход в систему')
    // Only the first page is linked; the row says nothing about missing pages.
    expect(screen.getAllByText('Architecture →')).toHaveLength(1)
    expect(screen.queryByText('No architecture page yet')).not.toBeInTheDocument()
  })

  it('tells a member a spec has no architecture page, without Create one', async () => {
    fetchMock.mockResolvedValue(json(200, { items: [{ label: 'spec:login', closed: 1, total: 3, docs: [] }] }))
    renderPanel('member')
    const none = await screen.findByText('No architecture page yet')
    expect(none).toHaveClass('ant-typography-secondary')
    expect(screen.queryByText('Create one')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Create an architecture page/ })).not.toBeInTheDocument()
  })

  it("gives a lead Create one, opening the editor prefilled with the spec under product/", async () => {
    fetchMock.mockResolvedValue(json(200, { items: [{ label: 'spec:login', closed: 1, total: 3, docs: [] }] }))
    renderPanel('lead')
    expect(await screen.findByText('No architecture page yet')).toBeInTheDocument()
    const create = screen.getByRole('link', { name: 'Create an architecture page for spec:login' })
    expect(create).toHaveTextContent('Create one')
    expect(create).toHaveAttribute('href', '/docs/_new?path=product%2F&spec=spec%3Alogin')
    expect(create.querySelector('.anticon-plus')).not.toBeNull()
  })

  it('reads No tickets yet with an empty bar for a spec only doc pages carry', async () => {
    fetchMock.mockResolvedValue(
      json(200, {
        items: [
          { label: 'spec:login', closed: 1, total: 3, docs: [] },
          { label: 'spec:payments', closed: 0, total: 0, docs: [{ ...loginDoc, path: 'product/payments' }] },
        ],
      }),
    )
    renderPanel('member')
    expect(await screen.findByText('No tickets yet')).toBeInTheDocument()
    expect(screen.queryByText('0 / 0 closed')).not.toBeInTheDocument()
    expect(screen.queryByText('All closed')).not.toBeInTheDocument()
    const bar = screen.getByLabelText('spec:payments: 0 of 0 closed')
    expect(bar.querySelector('.ant-progress-bg')?.getAttribute('style') ?? '').toMatch(/width: 0%|^$/)
    // Rows stay in server order: the 0/0 row is last.
    expect(screen.getAllByRole('link').map((a) => a.textContent)).toEqual([
      'spec:login',
      'spec:payments',
      'Architecture →',
    ])
  })

  it('fails on its own with Reload specs, which asks again', async () => {
    fetchMock.mockResolvedValue(json(500, { detail: 'boom' }))
    renderPanel()
    expect(await screen.findByText("Couldn't load spec progress.")).toBeInTheDocument()
    const calls = fetchMock.mock.calls.length
    fetchMock.mockResolvedValue(json(200, { items: [{ label: 'spec:login', closed: 3, total: 7 }] }))
    fireEvent.click(screen.getByRole('button', { name: 'Reload specs' }))
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(calls))
    expect(await screen.findByText('3 / 7 closed')).toBeInTheDocument()
  })

  it('shows a skeleton on first load', () => {
    fetchMock.mockReturnValue(new Promise(() => {}))
    const { container } = renderPanel()
    expect(container.querySelector('.ant-skeleton')).not.toBeNull()
  })
})
