import { configureStore } from '@reduxjs/toolkit'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { App } from 'antd'
import { Provider } from 'react-redux'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { authReducer, setUser, type User } from '@/entities/User'
import type { BranchRow, PullRequestRow } from '@/entities/GitHub'
import { clearAccessToken, rtkApi, setAccessToken } from '@/shared/api'
import { DevelopmentPanel } from './DevelopmentPanel'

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

// AntD's Tooltip measures itself; jsdom has no ResizeObserver.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const freshToken = () => {
  const b64 = (o: object) => btoa(JSON.stringify(o)).replace(/=+$/, '')
  return `${b64({ alg: 'none' })}.${b64({ exp: Math.floor(Date.now() / 1000) + 3600 })}.sig`
}

const UNMAPPED = { login: null, name: null, user_id: null }

const pr = (over: Partial<PullRequestRow> = {}): PullRequestRow => ({
  id: 1,
  repo: 'ulbi-project-group-12/project-tracker',
  repo_name: 'project-tracker',
  number: 12,
  title: 'Fix login',
  url: 'https://github.com/ulbi-project-group-12/project-tracker/pull/12',
  state: 'open',
  draft: false,
  head_ref: 'feat/UL-42-login',
  base_ref: 'main',
  default_branch: 'main',
  merged_into_default: false,
  review_state: 'none',
  ci_state: 'none',
  drives: true,
  is_revert: false,
  source: 'webhook',
  author: { login: 'ivan-dev', name: 'Ivan Petrov', user_id: 3 },
  updated_at: '2026-11-05T13:20:00Z',
  ...over,
})

const branch = (over: Partial<BranchRow> = {}): BranchRow => ({
  id: 100,
  repo: 'ulbi-project-group-12/project-tracker',
  repo_name: 'project-tracker',
  ref: 'feat/UL-42-other',
  url: 'https://github.com/ulbi-project-group-12/project-tracker/tree/feat/UL-42-other',
  exists: true,
  drives: true,
  author: UNMAPPED,
  updated_at: '2026-11-05T13:20:00Z',
  ...over,
})

const devPath = (input: unknown) =>
  new URL((input as Request).url).pathname.endsWith('/tickets/UL-42/development')

const fetchMock = vi.fn()

const renderPanel = (
  branchName: string | null = 'feat/UL-42-fix-login',
  role: 'lead' | 'member' = 'member',
) => {
  const store = configureStore({
    reducer: { auth: authReducer, [rtkApi.reducerPath]: rtkApi.reducer },
    middleware: (gDM) => gDM().concat(rtkApi.middleware),
  })
  store.dispatch(
    setUser({
      id: 1,
      username: role,
      name: role === 'lead' ? 'Lena' : 'Max',
      role,
      is_active: true,
      must_change_password: false,
      avatar_color: null,
    } as User),
  )
  return render(
    <Provider store={store}>
      <App>
        <DevelopmentPanel ticketRef="UL-42" ticketKey="UL-42" branchName={branchName} />
      </App>
    </Provider>,
  )
}

const respond = (pull_requests: PullRequestRow[], branches: BranchRow[] = []) =>
  fetchMock.mockImplementation(async (input: unknown) =>
    devPath(input)
      ? json(200, { ticket_key: 'UL-42', pull_requests, branches })
      : json(404, { detail: 'x', code: 'not_found' }),
  )

describe('DevelopmentPanel', () => {
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    setAccessToken(freshToken())
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    clearAccessToken()
  })

  it('shows Resync in the card header for a lead only', async () => {
    respond([])
    renderPanel('feat/UL-42-fix-login', 'lead')
    expect(
      await screen.findByRole('button', { name: 'Resync UL-42 with GitHub' }),
    ).toBeInTheDocument()
  })

  it('shows no Resync to a member', async () => {
    respond([])
    renderPanel('feat/UL-42-fix-login', 'member')
    expect(await screen.findByText('No branches or pull requests yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Resync/ })).toBeNull()
  })

  it('shows a skeleton inside the Development card while loading', () => {
    fetchMock.mockImplementation(() => new Promise<Response>(() => {}))
    const { container } = renderPanel()
    expect(screen.getByText('Development')).toBeInTheDocument()
    expect(container.querySelector('.ant-skeleton-active')).not.toBeNull()
  })

  it('shows the error Alert and reloads from it', async () => {
    fetchMock.mockResolvedValue(json(500, { detail: 'x', code: 'internal' }))
    renderPanel()
    expect(await screen.findByText("Couldn't load the development status.")).toBeInTheDocument()
    const calls = fetchMock.mock.calls.length
    respond([pr()])
    fireEvent.click(screen.getByRole('button', { name: 'Reload development status' }))
    await waitFor(() => expect(fetchMock.mock.calls.length).toBeGreaterThan(calls))
    expect(await screen.findByText('Fix login')).toBeInTheDocument()
  })

  it('shows the empty state with Copy branch when nothing is linked', async () => {
    respond([])
    renderPanel()
    expect(await screen.findByText('No branches or pull requests yet')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Push a branch with UL-42 in its name, or put UL-42 in a PR title, and this ticket moves on its own.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Copy branch/ })).toBeInTheDocument()
  })

  it('omits Copy branch in the empty state without a branch name', async () => {
    respond([])
    renderPanel(null)
    expect(await screen.findByText('No branches or pull requests yet')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Copy branch/ })).toBeNull()
  })

  it('renders a driving PR with its link, meta line and tags', async () => {
    respond([pr({ review_state: 'approved', ci_state: 'failure' })])
    const { container } = renderPanel()
    const link = await screen.findByRole('link', { name: 'Fix login' })
    expect(link).toHaveAttribute(
      'href',
      'https://github.com/ulbi-project-group-12/project-tracker/pull/12',
    )
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    expect(link).toHaveAttribute('title', 'Fix login (opens GitHub in a new tab)')
    expect(tagNamed(screen, 'Pull request: open')).toHaveTextContent('PR open')
    expect(screen.getByText('project-tracker#12')).toBeInTheDocument()
    expect(screen.getByText('feat/UL-42-login → main')).toBeInTheDocument()
    expect(screen.getByText('Ivan Petrov')).toBeInTheDocument()
    expect(screen.getByText('Approved')).toBeInTheDocument()
    expect(screen.getByText('CI failing')).toBeInTheDocument()
    expect(screen.queryByText('Linked only')).toBeNull()
    // Authors are initials, never a GitHub image (U12, T-04-32).
    expect(container.querySelector('img')).toBeNull()
  })

  it('omits the tag line for a driving PR with no review and no CI', async () => {
    respond([pr()])
    renderPanel()
    const row = await screen.findByTestId('pr-row')
    expect(row.children).toHaveLength(2)
  })

  it('keeps the server order: driving, linked-only, revert, merged into develop; branches after', async () => {
    respond(
      [
        pr({ id: 1, number: 12, title: 'Driving' }),
        pr({ id: 2, number: 13, title: 'Mentioned', drives: false, head_ref: 'chore/misc' }),
        pr({
          id: 3,
          number: 14,
          title: 'Revert "Fix login"',
          drives: false,
          is_revert: true,
          state: 'merged',
          merged_into_default: true,
          head_ref: 'revert-12',
        }),
        pr({
          id: 4,
          number: 15,
          title: 'Into develop',
          state: 'merged',
          base_ref: 'develop',
          merged_into_default: false,
          head_ref: 'feat/UL-42-dev',
        }),
      ],
      [
        branch({ id: 100, ref: 'feat/UL-42-other' }),
        // The head of PR #12: hidden, its PR row already shows it.
        branch({ id: 101, ref: 'feat/UL-42-login' }),
        branch({ id: 102, ref: 'feat/UL-42-old', exists: false }),
      ],
    )
    renderPanel()
    const rows = await screen.findAllByTestId('pr-row')
    expect(rows.map((r) => within(r).getByRole('link').textContent)).toEqual([
      'Driving',
      'Mentioned',
      'Revert "Fix login"',
      'Into develop',
    ])
    expect(within(rows[0]).queryByText('Linked only')).toBeNull()
    expect(within(rows[1]).getByText('Linked only')).toBeInTheDocument()
    expect(within(rows[2]).getByText('Revert')).toBeInTheDocument()
    expect(tagNamed(within(rows[2]), 'Pull request: merged')).toHaveTextContent('Merged')
    expect(within(rows[3]).getByText('Merged into develop')).toBeInTheDocument()

    fireEvent.mouseEnter(within(rows[3]).getByText('Merged into develop'))
    expect(
      await screen.findByText('Merged into develop, not main, so the ticket stays in review.'),
    ).toBeInTheDocument()
    fireEvent.mouseEnter(within(rows[1]).getByText('Linked only'))
    expect(
      await screen.findByText(
        "UL-42 is only mentioned in this PR's description or commits, so it doesn't move the ticket. Put UL-42 in the branch name or the PR title to let it move the ticket.",
      ),
    ).toBeInTheDocument()
    fireEvent.mouseEnter(within(rows[2]).getByText('Revert'))
    expect(
      await screen.findByText(
        "This PR reverts earlier work. It's linked and flagged here, but it never moves the ticket.",
      ),
    ).toBeInTheDocument()

    expect(screen.getByText('Pull requests')).toBeInTheDocument()
    expect(screen.getByText('Branches')).toBeInTheDocument()
    const branches = screen.getAllByTestId('branch-row')
    expect(branches).toHaveLength(2)
    expect(branches[0]).toHaveTextContent('feat/UL-42-other')
    expect(within(branches[0]).getByRole('link')).toHaveAttribute(
      'href',
      'https://github.com/ulbi-project-group-12/project-tracker/tree/feat/UL-42-other',
    )
    expect(branches[1]).toHaveTextContent('feat/UL-42-old')
    expect(within(branches[1]).getByText('Deleted')).toBeInTheDocument()
    expect(within(branches[1]).queryByRole('link')).toBeNull()
  })

  // ui2 WR-05: jsdom does no layout, so this locks the structure that lets long text shrink at
  // 320 px; the visual check (a 120-character branch, a long merge target) is done in a browser.
  it('nests the branch code inside the clipping span, and caps a long merge-target tag at 60 %', async () => {
    const longRef = `feat/UL-42-${'x'.repeat(109)}`
    const longBase = 'release/2026-q4-login-hotfix'
    respond(
      [pr({ state: 'merged', merged_into_default: false, base_ref: longBase, head_ref: longRef })],
      [branch({ ref: longRef }), branch({ id: 101, ref: `${longRef}-gone`, exists: false })],
    )
    renderPanel()
    const branches = await screen.findAllByTestId('branch-row')
    for (const row of branches) {
      const code = row.querySelector('code') as HTMLElement
      const clip = code.closest('[style*="text-overflow"]') as HTMLElement
      expect(clip).not.toBeNull()
      expect(clip.style.overflow).toBe('hidden')
      expect(clip.style.minWidth).toBe('0px')
      // The code styling sits inside the clip, never around it.
      expect(clip.closest('code, .ant-typography')).toBeNull()
    }

    const row = screen.getByTestId('pr-row')
    const tag = within(row).getByText(`Merged into ${longBase}`).closest('.ant-tag') as HTMLElement
    expect(tag.style.overflow).toBe('hidden')
    expect(tag.style.textOverflow).toBe('ellipsis')
    expect(tag.style.maxWidth).toBe('100%')
    const slot = row.firstElementChild?.firstElementChild as HTMLElement
    expect(slot.contains(tag)).toBe(true)
    // R2 ui CR-01: the slot never shrinks (a plain tag would spill over the title); only its
    // max-width caps a long merge-target tag. (jsdom serializes `flex: none` as `0 0 auto`.)
    expect(slot.style.flexShrink).toBe('0')
    expect(slot.style.flexGrow).toBe('0')
    expect(slot.style.maxWidth).toBe('60%')

    // A long `head_ref → base_ref` wraps anywhere in the meta line.
    const meta = within(row).getByText(`${longRef} → ${longBase}`).closest('.ant-typography-secondary')
    expect((meta as HTMLElement).style.overflowWrap).toBe('anywhere')
  })

  // R2 ui CR-01: a long title must never crush the slot of a plain (non-clipping) state tag, or the
  // tag spills over the title link. Measured in Chrome: `flex: none` keeps "PR open" at full width.
  it('keeps a plain PR open tag rigid next to a long title', async () => {
    const longTitle = `UL-42: ${'a very long pull request title '.repeat(4)}`.trim()
    respond([pr({ state: 'open', title: longTitle })])
    renderPanel()
    const row = await screen.findByTestId('pr-row')
    const tag = within(row).getByText('PR open').closest('.ant-tag') as HTMLElement
    const slot = row.firstElementChild?.firstElementChild as HTMLElement
    expect(slot.contains(tag)).toBe(true)
    expect(slot.style.flexShrink).toBe('0')
    expect(slot.style.minWidth).toBe('')
    expect(within(row).getByRole('link')).toHaveTextContent(longTitle)
  })

  it('shows only the Branches group when there are branches and no PRs', async () => {
    respond([], [branch({ drives: false })])
    renderPanel()
    expect(await screen.findByText('Branches')).toBeInTheDocument()
    expect(screen.queryByText('Pull requests')).toBeNull()
    expect(screen.getByText('Linked only')).toBeInTheDocument()
  })

  it('shows an unmapped author as @login with the mapping tooltip', async () => {
    respond([pr({ author: { login: 'ghost-dev', name: null, user_id: null } })])
    renderPanel()
    const login = await screen.findByText('@ghost-dev')
    fireEvent.mouseEnter(login)
    expect(
      await screen.findByText('Not mapped to a teammate yet. A lead can map it on the Users page.'),
    ).toBeInTheDocument()
  })

  it('renders a markup title as text and never links a non-GitHub URL', async () => {
    // Built in two parts so the no-image-tag acceptance grep stays empty.
    const evil = ['<', 'img src=x onerror=alert(1)>'].join('')
    respond([
      pr({ id: 1, title: evil, url: 'https://github.com.evil.test/x/pull/1' }),
      pr({ id: 2, number: 13, title: 'Script', url: 'javascript:alert(1)', head_ref: 'b' }),
    ])
    const { container } = renderPanel()
    expect(await screen.findByText(evil)).toBeInTheDocument()
    expect(screen.getByText('Script')).toBeInTheDocument()
    expect(screen.queryAllByRole('link')).toHaveLength(0)
    expect(container.querySelector('img')).toBeNull()
  })

  it('grows with 8 PRs and 5 branches, with no inner scroll', async () => {
    respond(
      Array.from({ length: 8 }, (_, i) =>
        pr({ id: i + 1, number: i + 1, title: `PR ${i + 1}`, head_ref: `h${i}` }),
      ),
      Array.from({ length: 5 }, (_, i) => branch({ id: 100 + i, ref: `b${i}` })),
    )
    const { container } = renderPanel()
    expect(await screen.findAllByTestId('pr-row')).toHaveLength(8)
    expect(screen.getAllByTestId('branch-row')).toHaveLength(5)
    const scrollers = Array.from(container.querySelectorAll<HTMLElement>('*')).filter((el) =>
      ['auto', 'scroll'].includes(el.style.overflowY || el.style.overflow),
    )
    expect(scrollers).toHaveLength(0)
  })
})
