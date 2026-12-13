import { useRef, useState, type ReactNode } from 'react'
import { App, Button, Card, Flex, Select, Space, Tag, Typography, theme } from 'antd'
import { EyeOutlined, UserAddOutlined, UserDeleteOutlined } from '@ant-design/icons'
import { useDispatch, useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { useCycleLabels, weekJoinNote } from '@/entities/Cycle'
import { isBacklogNum, sortByNum, useListPhasesQuery, type PhaseRow } from '@/entities/Phase'
import {
  AREAS,
  assigneesForbidden,
  PRIORITIES,
  selfAssignStale,
  STATUSES,
  TYPES,
  useListWatchersQuery,
  usePatchTicketMutation,
  useReadFreshTickets,
  useUnwatchTicketMutation,
  useWatchTicketMutation,
  withAssignee,
  withoutAssignee,
  type Ticket,
  type TicketArea,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
} from '@/entities/Ticket'
import { selectCanAssignOthers, selectUser, useLazyMeQuery } from '@/entities/User'
import { toastWithWipWarnings, wipWarningLines } from '@/entities/Wip'
import { GENERIC_ERROR, errorMessage, getErrorCode, rtkApi } from '@/shared/api'
import { getRoutePhase } from '@/shared/const/router'
import { useLanguageContext } from '@/shared/lib/language'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

const { Text } = Typography

// The Phase Select's value for "no phase" (phase ids are positive integers, so it never collides).
const NO_PHASE = 'none'
type PhaseValue = number | typeof NO_PHASE

// An option, or a group (Phases, Backlog) holding options.
interface PhaseOption {
  value?: PhaseValue
  label: string
  title: string
  done?: boolean
  options?: PhaseOption[]
}

/** `5 · Theme` for a numbered phase, `999.4 · Title` for a backlog item (UI-SPEC U25). */
const phaseOption = (p: PhaseRow): PhaseOption => ({
  value: p.id,
  label: `${p.num} · ${!p.is_backlog && p.theme ? p.theme : p.title}`,
  title: p.title,
  done: p.status === 'DONE',
})

/**
 * None, then the Phases group (number order) and the Backlog group (999.x order; D-11). The
 * ticket's own phase is added when the list doesn't hold it yet (loading, or a phase created a
 * moment ago), so the Select shows a name instead of a bare id.
 */
const phaseOptions = (phases: readonly PhaseRow[], current: Ticket['phase']): PhaseOption[] => {
  const sorted = sortByNum(phases)
  const rows = sorted.map((p) => ({ num: p.num, option: phaseOption(p) }))
  if (current && !rows.some((r) => r.option.value === current.id)) {
    rows.push({
      num: current.num,
      option: {
        value: current.id,
        label: `${current.num} · ${current.title}`,
        title: current.title,
        done: false,
      },
    })
  }
  const numbered = rows.filter((r) => !isBacklogNum(r.num)).map((r) => r.option)
  const backlog = rows.filter((r) => isBacklogNum(r.num)).map((r) => r.option)
  return [
    { value: NO_PHASE, label: 'None', title: 'None', done: false },
    ...(numbered.length ? [{ label: 'Phases', title: 'Phases', options: numbered }] : []),
    ...(backlog.length ? [{ label: 'Backlog', title: 'Backlog', options: backlog }] : []),
  ]
}

/** What one pick changed: the entries it added to the list and the ones it took out. */
interface Delta<T> {
  added: T[]
  removed: T[]
}

const diff = <T,>(from: T[], to: T[]): Delta<T> => ({
  added: to.filter((x) => !from.includes(x)),
  removed: from.filter((x) => !to.includes(x)),
})

const sameList = <T,>(a: T[], b: T[]) => a.length === b.length && a.every((x, i) => x === b[i])

/**
 * `value` without a refused pick's change: what it added goes, what it took out comes back,
 * except for the entries a later pick added or took out itself.
 */
const withoutPick = <T,>(value: T[], refused: Delta<T>, later: Delta<T>[]): T[] => {
  const addedLater = later.flatMap((d) => d.added)
  const removedLater = later.flatMap((d) => d.removed)
  const kept = value.filter((x) => !refused.added.includes(x) || addedLater.includes(x))
  const back = refused.removed.filter((x) => !removedLater.includes(x) && !kept.includes(x))
  return [...kept, ...back]
}

/**
 * One field's run of PATCHes on one ticket: the list the PATCH in flight was built on and the list
 * it sent, the list the Select shows now, and the picks made since it went out.
 */
interface ListRun<T> {
  base: T[]
  sent: T[]
  value: T[]
  later: Delta<T>[]
  send: (next: T[]) => Promise<boolean>
}

/**
 * A whole-list field (Assignees, Labels) while its own PATCHes run: the Select shows the list the
 * last pick made, so a quick second pick builds on the first instead of on the cached ticket from
 * before it, and no pick is lost (R2 WR-03). One PATCH runs at a time: the picks made meanwhile
 * go out together once it settles. When the server refuses a PATCH (an `invalid_labels`, an
 * assignee deactivated meanwhile), its pick's change is taken out of the list first, so a valid
 * pick made meanwhile goes through instead of being refused with it (R3 IN-01). Once the last
 * PATCH settles, the cached ticket (that PATCH's answer, or after a failure the refetched server
 * ticket) shows again.
 */
const useListEdit = <T,>(
  ticketId: number,
  confirmed: T[],
  send: (next: T[]) => Promise<boolean>,
) => {
  // The lists shown per ticket while their runs last (state, so the Select re-renders); the runs
  // themselves live in a ref, so a settle reads the picks made since without a stale closure.
  const [shown, setShown] = useState<ReadonlyMap<number, T[]>>(() => new Map())
  const runs = useRef(new Map<number, ListRun<T>>())

  const show = (id: number, value: T[] | null) =>
    setShown((m) => {
      const next = new Map(m)
      if (value === null) next.delete(id)
      else next.set(id, value)
      return next
    })

  const go = (id: number, run: ListRun<T>) => {
    // A macrotask later: the mutation's promise can settle before its `onQueryStarted` has
    // written the answer into the cached ticket, and the Select must not show the list from
    // before the picks in between.
    void run.send(run.sent).then((ok) => setTimeout(() => settle(id, run, ok)))
  }

  const settle = (id: number, run: ListRun<T>, ok: boolean) => {
    if (runs.current.get(id) !== run) return
    // The picks made meanwhile, built on what the server now holds.
    const base = ok ? run.sent : run.base
    const value = ok ? run.value : withoutPick(run.value, diff(run.base, run.sent), run.later)
    if (run.later.length === 0 || sameList(value, base)) {
      runs.current.delete(id)
      show(id, null)
      return
    }
    run.base = base
    run.sent = value
    run.value = value
    run.later = []
    show(id, value)
    go(id, run)
  }

  const change = (next: T[]) => {
    const run = runs.current.get(ticketId)
    if (run) {
      run.later.push(diff(run.value, next))
      run.value = next
      run.send = send
      show(ticketId, next)
      return
    }
    const fresh: ListRun<T> = { base: confirmed, sent: next, value: next, later: [], send }
    runs.current.set(ticketId, fresh)
    show(ticketId, next)
    go(ticketId, fresh)
  }

  const value = shown.get(ticketId) ?? confirmed
  // Busy while the Select shows its own list (for assistive tech, and for tests to wait on).
  return [value, change, shown.has(ticketId)] as const
}

interface Props {
  ticket: Ticket
  /**
   * Slots the page fills, because a feature must not import another feature (FSD): `cycleSlot`
   * is the Cycle row's value after Assignees, `takeSlot` sits under Watch (Take, D-20).
   */
  cycleSlot?: ReactNode
  takeSlot?: ReactNode
}

export const TicketSidebar = ({ ticket, cycleSlot, takeSlot }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language } = useLanguageContext()
  const dispatch = useDispatch()
  const me = useSelector(selectUser)
  // A lead or a sub-lead gets the full picker; a plain member only adds or removes themselves
  // (D-01, D-07, UI-SPEC §5). The server is the guard either way.
  const canAssign = useSelector(selectCanAssignOthers)
  const [fetchMe] = useLazyMeQuery()
  const { users, nameOf, byId } = useUsersById()
  const [patch] = usePatchTicketMutation()
  const [watch] = useWatchTicketMutation()
  const [unwatch] = useUnwatchTicketMutation()
  const { data: watchers = [] } = useListWatchersQuery(ticket.id)
  const { current: currentCycle } = useCycleLabels()

  // Every active user may set a ticket's phase (D-05), so the options load for everyone; the list
  // is cached across tickets ('PhaseList') and refreshed by any phase or ticket write.
  const {
    data: phaseList,
    isLoading: phasesLoading,
    isError: phasesFailed,
    refetch: refetchPhases,
  } = useListPhasesQuery({ view: 'all' })
  const phasesError = phasesFailed && !phaseList

  const amWatching = me ? watchers.includes(me.id) : false

  // True once the server took the change; a refusal is toasted here and answers false.
  // `wipLine` is set for the status and assignee changes: a PATCH that puts someone over a WIP
  // limit answers `wip_warnings`, and the toast then reads that line first, then one line per
  // warning (D-06, D-07, UI-SPEC §3). It gets the answer, so a status line can add the board's
  // "Added to this week…" sentence. Without warnings these saves stay silent, as before. The
  // change is saved either way; nothing is reverted or disabled.
  // `selfOnly`: the plain member's own button sent it (see `changeSelf`), which changes nobody
  // but the viewer, so a `forbidden` there can only mean a stale list (WR-02).
  const updatePatch = async (
    body: Record<string, unknown>,
    wipLine?: (res: Ticket) => string,
    selfOnly = false,
  ): Promise<boolean> => {
    try {
      const res = await patch({ id: ticket.id, patch: body }).unwrap()
      if (wipLine !== undefined) {
        const lines = wipWarningLines(res.wip_warnings ?? [], me?.id, (id) => byId.get(id)?.name)
        if (lines.length > 0) toastWithWipWarnings(message, wipLine(res), lines)
      }
      return true
    } catch (e) {
      const code = getErrorCode(e)
      if (code === 'forbidden' && selfOnly) {
        // The member's request held only their own change, so someone else's assignment moved
        // after the list was read; the role is not the reason and /auth/me cannot help (a plain
        // member's flag never goes from on to off). Reload the ticket and say to try again.
        message.error(selfAssignStale(language))
        dispatch(
          rtkApi.util.invalidateTags([
            { type: 'Ticket', id: ticket.id },
            { type: 'TicketList', id: 'LIST' },
          ]),
        )
        return false
      }
      if (code === 'forbidden' && 'assignees' in body) {
        // Only someone else's assignment is refused, so the ticket changed meanwhile or the
        // sub-lead flag was removed: load the current assignees and the current flag, so the
        // controls match what the server allows (UI-SPEC §1, §5).
        message.error(assigneesForbidden(language))
        dispatch(rtkApi.util.invalidateTags([{ type: 'Ticket', id: ticket.id }]))
        void fetchMe()
        return false
      }
      if (code === 'unknown_phases') {
        // The phase was deleted meanwhile. The code's own line names Depends on, which is wrong
        // here; the ticket gets the not-found line and fresh options instead.
        message.error(errorMessage('not_found'))
        void refetchPhases()
        return false
      }
      // A code with its own copy (for example `invalid_labels`, WR-R2-01) says what to change.
      const copy = errorMessage(code)
      message.error(copy === GENERIC_ERROR ? 'Update failed' : copy)
      return false
    }
  }

  const [assignees, setAssignees, assigneesBusy] = useListEdit(ticket.id, ticket.assignees, (v) =>
    // Not in the spec's line-1 table (that names status moves); added in the review fixes.
    updatePatch({ assignees: v }, () => `${ticket.key}: assignees saved.`),
  )
  const [labels, setLabels, labelsBusy] = useListEdit(ticket.id, ticket.labels, (v) =>
    updatePatch({ labels: v }),
  )

  // The member's one button: the server's current list plus or minus only the viewer, so the
  // server sees no change to anyone else (UI-SPEC §5). The ticket is read again first (WR-02):
  // the cached list may predate a lead's or a sub-lead's change, and sending it back would undo
  // that change and be refused. If the read fails, the cached list is used. The ref stops a
  // double click before `loading` renders; it is released a macrotask after the answer, once the
  // cached ticket holds it (as useListEdit).
  const readFresh = useReadFreshTickets()
  const selfInFlight = useRef(false)
  const [selfBusy, setSelfBusy] = useState(false)
  const amAssigned = me ? ticket.assignees.includes(me.id) : false
  const changeSelf = async (meId: number, assign: boolean) => {
    if (selfInFlight.current) return
    selfInFlight.current = true
    setSelfBusy(true)
    try {
      const base = (await readFresh([ticket.id])).get(ticket.id)?.assignees ?? ticket.assignees
      const next = assign ? withAssignee(base, meId) : withoutAssignee(base, meId)
      await updatePatch({ assignees: next }, () => `${ticket.key}: assignees saved.`, true)
      await new Promise((r) => setTimeout(r))
    } finally {
      selfInFlight.current = false
      setSelfBusy(false)
    }
  }

  const toggleWatch = async () => {
    try {
      if (amWatching) await unwatch(ticket.id).unwrap()
      else await watch(ticket.id).unwrap()
    } catch {
      message.error('Could not update watch state')
    }
  }

  return (
    <Card size="small">
      <Space orientation="vertical" style={{ width: '100%' }}>
        <Button
          block
          type={amWatching ? 'default' : 'primary'}
          icon={<EyeOutlined />}
          onClick={toggleWatch}
        >
          {amWatching ? 'Watching' : 'Watch'}
        </Button>
        {takeSlot}

        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Status</Text>
          <Select
            value={ticket.status}
            style={{ width: '100%' }}
            options={STATUSES.map((s) => ({ label: s, value: s }))}
            onChange={(v) => {
              const before = ticket.cycle_key
              updatePatch({ status: v as TicketStatus }, (res) =>
                [`${ticket.key} → ${v}. Saved.`, weekJoinNote(v, before, res, currentCycle?.key)]
                  .filter(Boolean)
                  .join(' '),
              )
            }}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Priority</Text>
          <Select
            value={ticket.priority}
            style={{ width: '100%' }}
            options={PRIORITIES.map((p) => ({ label: p, value: p }))}
            onChange={(v) => updatePatch({ priority: v as TicketPriority })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Type</Text>
          <Select
            value={ticket.type}
            style={{ width: '100%' }}
            options={TYPES.map((t) => ({ label: t, value: t }))}
            onChange={(v) => updatePatch({ type: v as TicketType })}
          />
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Area</Text>
          <Select
            value={ticket.area}
            style={{ width: '100%' }}
            options={AREAS.map((a) => ({ label: a, value: a }))}
            onChange={(v) => updatePatch({ area: v as TicketArea })}
          />
        </div>
        <div aria-busy={assigneesBusy || selfBusy || undefined}>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Assignees</Text>
          {canAssign ? (
            <Select<number[]>
              aria-label="Assignees"
              mode="multiple"
              value={assignees}
              allowClear
              showSearch
              optionFilterProp="label"
              style={{ width: '100%' }}
              placeholder="Unassigned"
              options={users.map((u) => ({ label: u.name, value: u.id }))}
              onChange={setAssignees}
            />
          ) : (
            <>
              {ticket.assignees.length > 0 ? (
                <Flex wrap gap={token.marginXXS} role="list" aria-label="Assignees">
                  {ticket.assignees.map((id) => {
                    const name = me && id === me.id ? `${me.name} (you)` : nameOf(id)
                    return (
                      <Tag
                        key={id}
                        role="listitem"
                        title={name}
                        style={{
                          maxWidth: '100%',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          marginInlineEnd: 0,
                        }}
                      >
                        {name}
                      </Tag>
                    )
                  })}
                </Flex>
              ) : (
                <div>
                  <Text type="secondary">Unassigned</Text>
                </div>
              )}
              {me && (amAssigned || !takeSlot) && (
                <Button
                  block
                  icon={amAssigned ? <UserDeleteOutlined /> : <UserAddOutlined />}
                  loading={selfBusy}
                  aria-label={
                    amAssigned ? `Unassign me from ${ticket.key}` : `Assign me to ${ticket.key}`
                  }
                  style={{ marginTop: token.marginXS }}
                  onClick={() => void changeSelf(me.id, !amAssigned)}
                >
                  {amAssigned ? 'Unassign me' : 'Assign me'}
                </Button>
              )}
            </>
          )}
        </div>
        {cycleSlot && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Cycle</Text>
            <div>{cycleSlot}</div>
          </div>
        )}
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Phase</Text>
          <Select<PhaseValue, PhaseOption>
            aria-label="Phase"
            value={phasesError ? undefined : (ticket.phase?.id ?? NO_PHASE)}
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            loading={phasesLoading}
            disabled={phasesLoading || phasesError}
            placeholder={phasesError ? "Couldn't load phases" : undefined}
            options={phasesError ? [] : phaseOptions(phaseList?.phases ?? [], ticket.phase)}
            optionRender={(o) => (
              <>
                {o.label}
                {o.data.done && (
                  <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                    {' · Done'}
                  </Text>
                )}
              </>
            )}
            onChange={(v) => updatePatch({ phase_id: v === NO_PHASE ? null : v })}
          />
          {phasesError && (
            <Button type="link" size="small" onClick={() => void refetchPhases()}>
              Reload phases
            </Button>
          )}
          {/* From the ticket's own phase, so the link is there before the options load. */}
          {ticket.phase && (
            <div>
              <Link to={getRoutePhase(ticket.phase.num)} style={{ fontSize: token.fontSizeSM }}>
                View phase {ticket.phase.num}
              </Link>
            </div>
          )}
        </div>
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Reporter</Text>
          <div>{nameOf(ticket.reporter_id)}</div>
        </div>
        {ticket.branch_name && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Branch</Text>
            {/* The manual-copy fallback for Copy branch: selectable, the full value in title. */}
            <Text
              code
              ellipsis
              title={ticket.branch_name}
              style={{ display: 'block', maxWidth: '100%', userSelect: 'all' }}
            >
              {ticket.branch_name}
            </Text>
          </div>
        )}
        <div aria-busy={labelsBusy || undefined}>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Labels</Text>
          <Select
            aria-label="Labels"
            mode="tags"
            value={labels}
            style={{ width: '100%' }}
            onChange={setLabels}
            tokenSeparators={[',', ' ']}
          />
        </div>
        {watchers.length > 0 && (
          <div>
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Watchers</Text>
            <div>
              {watchers.map((id) => <Tag key={id}>{nameOf(id)}</Tag>)}
            </div>
          </div>
        )}
      </Space>
    </Card>
  )
}
