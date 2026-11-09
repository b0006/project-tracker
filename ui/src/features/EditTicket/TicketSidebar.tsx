import { useState, type ReactNode } from 'react'
import { App, Button, Card, Select, Space, Tag, Typography, theme } from 'antd'
import { EyeOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { isBacklogNum, sortByNum, useListPhasesQuery, type PhaseRow } from '@/entities/Phase'
import {
  AREAS,
  PRIORITIES,
  STATUSES,
  TYPES,
  useListWatchersQuery,
  usePatchTicketMutation,
  useUnwatchTicketMutation,
  useWatchTicketMutation,
  type Ticket,
  type TicketArea,
  type TicketPriority,
  type TicketStatus,
  type TicketType,
} from '@/entities/Ticket'
import { selectUser } from '@/entities/User'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import { getRoutePhase } from '@/shared/const/router'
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

/**
 * A whole-list field (Assignees, Labels) while its own PATCHes run: the Select shows the list the
 * last pick sent, so a quick second pick builds on the first instead of on the cached ticket from
 * before it, and no pick is lost (R2 WR-03). Once the last of them settles, the cached ticket
 * (that PATCH's answer, or after a failure the refetched server's ticket) shows again.
 */
const useListEdit = <T,>(
  ticketId: number,
  confirmed: T[],
  send: (next: T[]) => Promise<unknown>,
) => {
  const [pending, setPending] = useState<{ ticketId: number; value: T[]; inFlight: number } | null>(
    null,
  )
  const change = (next: T[]) => {
    setPending((p) => ({
      ticketId,
      value: next,
      inFlight: p?.ticketId === ticketId ? p.inFlight + 1 : 1,
    }))
    // A macrotask later: the mutation's promise can settle before its `onQueryStarted` has
    // written the answer into the cached ticket, and the Select must not show the list from
    // before both picks in between.
    void send(next).finally(() =>
      setTimeout(() =>
        setPending((p) => {
          if (p === null || p.ticketId !== ticketId) return p
          return p.inFlight > 1 ? { ...p, inFlight: p.inFlight - 1 } : null
        }),
      ),
    )
  }
  const value = pending?.ticketId === ticketId ? pending.value : confirmed
  return [value, change] as const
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
  const me = useSelector(selectUser)
  const { users, nameOf } = useUsersById()
  const [patch] = usePatchTicketMutation()
  const [watch] = useWatchTicketMutation()
  const [unwatch] = useUnwatchTicketMutation()
  const { data: watchers = [] } = useListWatchersQuery(ticket.id)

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

  const updatePatch = async (body: Record<string, unknown>) => {
    try {
      await patch({ id: ticket.id, patch: body }).unwrap()
    } catch (e) {
      const code = getErrorCode(e)
      if (code === 'unknown_phases') {
        // The phase was deleted meanwhile. The code's own line names Depends on, which is wrong
        // here; the ticket gets the not-found line and fresh options instead.
        message.error(errorMessage('not_found'))
        void refetchPhases()
        return
      }
      // A code with its own copy (for example `invalid_labels`, WR-R2-01) says what to change.
      const copy = errorMessage(code)
      message.error(copy === GENERIC_ERROR ? 'Update failed' : copy)
    }
  }

  const [assignees, setAssignees] = useListEdit(ticket.id, ticket.assignees, (v) =>
    updatePatch({ assignees: v }),
  )
  const [labels, setLabels] = useListEdit(ticket.id, ticket.labels, (v) =>
    updatePatch({ labels: v }),
  )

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
            onChange={(v) => updatePatch({ status: v as TicketStatus })}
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
        <div>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>Assignees</Text>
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
        <div>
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
