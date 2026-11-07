import type { ReactNode } from 'react'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import type { StuckTicket, TeamPerson, TeamTicket } from '@/entities/Team'
import { PersonCard, StuckPanel } from './index'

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

  it('labels a free person Free and nothing else: no inactivity wording', () => {
    renderIn(<PersonCard person={person({ free: true })} today={TODAY} isMe={false} />)
    const tags = Array.from(document.querySelectorAll('.ant-tag')).map((t) => t.textContent)
    expect(tags).toEqual(['Free'])
    expect(document.body.textContent).not.toMatch(/inactive|not working/i)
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
        'Tickets in progress, in review or blocked with no status change for 3 days or more. Oldest first.',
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
        'Nothing is stuck. Every ticket in progress, in review or blocked changed status in the last 4 days.',
      ),
    ).toBeInTheDocument()
  })
})
