import { useRef, useState, type ReactNode } from 'react'
import { App, Button, Select, Space, Tooltip } from 'antd'
import { DeleteOutlined, UserAddOutlined, UserDeleteOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import {
  assigneesForbidden,
  PRIORITIES,
  selfAssignStaleBulk,
  STATUSES,
  useBulkPatchTicketsMutation,
  useDeleteTicketMutation,
  useReadFreshTickets,
  withAssignee,
  withoutAssignee,
  type BulkPatchItem,
  type BulkPatchResponse,
  type Ticket,
  type TicketPriority,
  type TicketStatus,
} from '@/entities/Ticket'
import { selectCanAssignOthers, selectUser, useLazyMeQuery } from '@/entities/User'
import { errorMessage, getErrorCode, rtkApi } from '@/shared/api'
import { useAppDispatch } from '@/shared/lib/hooks'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { useUsersById } from '@/shared/lib/tickets/useUsersById'

/** English `1 ticket` / `2 tickets`, Russian `1 тикет` / `2 тикета` / `5 тикетов`. */
const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }
/** The noun in the Assign me / Unassign me accessible names. */
const SELECTED_TICKET_FORMS: CountForms = {
  one: 'selected ticket',
  ruOne: 'выбранный тикет',
  ruFew: 'выбранных тикета',
  ruMany: 'выбранных тикетов',
}

interface Props {
  /** The selected rows on screen, with their current assignees (the member path needs them). */
  tickets: Pick<Ticket, 'id' | 'assignees'>[]
  onClear: () => void
  onDone?: () => void
}

type SelfChange = 'assign' | 'unassign'

export const BulkActions = ({ tickets, onClear, onDone }: Props) => {
  const { users } = useUsersById()
  const { t, language } = useLanguageContext()
  const { message, modal } = App.useApp()
  const [bulkPatch] = useBulkPatchTicketsMutation()
  const [deleteTicket] = useDeleteTicketMutation()
  // A lead or a sub-lead replaces whole lists; a plain member only adds or removes themselves
  // (D-01, D-07, UI-SPEC §6). The server is the guard either way.
  const canAssign = useSelector(selectCanAssignOthers)
  const me = useSelector(selectUser)
  const [fetchMe] = useLazyMeQuery()
  const readFresh = useReadFreshTickets()
  const dispatch = useAppDispatch()
  // One member request at a time: the ref stops a double click before `loading` renders.
  const selfInFlight = useRef(false)
  const [pending, setPending] = useState<SelfChange | null>(null)
  // The lead / sub-lead picker (IN-07): chip changes collect in `assigneesDraft` while the list is
  // open and go out as one full list when it closes (or at once for a chip removed with the list
  // closed). `assigneesQueue` runs the requests one after another, so a later list never lands
  // before an earlier one.
  const assigneesDraft = useRef<number[] | null>(null)
  const assigneesOpen = useRef(false)
  const assigneesQueue = useRef<Promise<void>>(Promise.resolve())

  if (tickets.length === 0) return null

  const ticketIds = tickets.map((t) => t.id)

  // One request per action, all-or-nothing on the server (D-05). A failure keeps the selection
  // (no onDone) and says why; a `forbidden` can only be an assignment, so it gets the assignment
  // line and the session's user is read again, in case the sub-lead flag was removed. `selfOnly`
  // marks the plain member's Assign me / Unassign me, which change nobody but the member: there
  // a `forbidden` means a ticket changed after its list was read (WR-02), so those tickets and
  // the list are reloaded and the member is told to try again; /auth/me cannot help.
  const send = async (
    items: BulkPatchItem[],
    success: (r: BulkPatchResponse) => string,
    selfOnly = false,
  ) => {
    try {
      const r = await bulkPatch(items).unwrap()
      message.success(success(r))
      onDone?.()
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'forbidden' && selfOnly) {
        message.error(selfAssignStaleBulk(language))
        dispatch(
          rtkApi.util.invalidateTags([
            ...items.map((item) => ({ type: 'Ticket' as const, id: item.id })),
            { type: 'TicketList', id: 'LIST' },
          ]),
        )
      } else if (code === 'forbidden') {
        message.error(assigneesForbidden(language))
        void fetchMe()
      } else {
        message.error(errorMessage(code, language))
      }
    }
  }

  const patchAll = (patch: Record<string, unknown>) =>
    send(ticketIds.map((id) => ({ id, ...patch })), (r) =>
      t('ticketAction.updated', { n: counted(r.updated, language, TICKET_FORMS) }),
    )

  // Sends the picked list once, after any request still out. Each patch replaces the whole
  // assignees array; empty = clear all assignees.
  const applyAssignees = () => {
    const values = assigneesDraft.current
    if (values === null) return
    assigneesDraft.current = null
    assigneesQueue.current = assigneesQueue.current.then(() => patchAll({ assignees: values }))
  }

  // Each ticket keeps its own list plus or minus the member; tickets with nothing to change are
  // left out, so nobody else's assignment is touched (UI-SPEC P10).
  const toAssign = me ? tickets.filter((t) => !t.assignees.includes(me.id)) : []
  const toUnassign = me ? tickets.filter((t) => t.assignees.includes(me.id)) : []

  // Which tickets to send comes from the rows on screen; each body is built from the ticket as
  // the server has it now (WR-02): a row's list may predate a lead's or a sub-lead's change, and
  // sending it back would undo that change and refuse the whole request. A ticket that could not
  // be read keeps its row's list.
  const changeSelf = async (kind: SelfChange) => {
    if (!me || selfInFlight.current) return
    selfInFlight.current = true
    setPending(kind)
    try {
      const assign = kind === 'assign'
      const targets = assign ? toAssign : toUnassign
      const fresh = await readFresh(targets.map((t) => t.id))
      const items = targets.map((t) => {
        const base = fresh.get(t.id)?.assignees ?? t.assignees
        return { id: t.id, assignees: assign ? withAssignee(base, me.id) : withoutAssignee(base, me.id) }
      })
      await send(
        items,
        (r) =>
          assign
            ? t('ticketAction.assignedYouTo', { n: counted(r.updated, language, TICKET_FORMS) })
            : t('ticketAction.unassignedYouFrom', { n: counted(r.updated, language, TICKET_FORMS) }),
        true,
      )
    } finally {
      selfInFlight.current = false
      setPending(null)
    }
  }

  // A button with nothing to change is disabled; the span carries its Tooltip (the `guarded()`
  // precedent: a disabled button fires no hover events).
  const selfButton = (kind: SelfChange, n: number, reason: string) => {
    const assign = kind === 'assign'
    const button = (
      <Button
        icon={assign ? <UserAddOutlined /> : <UserDeleteOutlined />}
        loading={pending === kind}
        disabled={n === 0 || (pending !== null && pending !== kind)}
        aria-label={
          assign
            ? t('ticketAction.assignMeAria', {
                n: counted(n, language, SELECTED_TICKET_FORMS),
              })
            : t('ticketAction.unassignMeAria', {
                n: counted(n, language, SELECTED_TICKET_FORMS),
              })
        }
        onClick={() => void changeSelf(kind)}
      >
        {assign ? t('ticketAction.assignMe') : t('ticketAction.unassignMe')}
      </Button>
    )
    const shown: ReactNode =
      n === 0 ? (
        <Tooltip title={reason}>
          <span>{button}</span>
        </Tooltip>
      ) : (
        button
      )
    return shown
  }

  const confirmDelete = () => {
    modal.confirm({
      title: t('ticketAction.deleteTitle', {
        n: counted(ticketIds.length, language, TICKET_FORMS),
      }),
      content: t('ticketAction.deletePermanent'),
      okText: t('ticketAction.delete'),
      okButtonProps: { danger: true },
      onOk: async () => {
        for (const id of ticketIds) await deleteTicket(id).unwrap()
        message.success(
          t('ticketAction.deleted', { n: counted(ticketIds.length, language, TICKET_FORMS) }),
        )
        onDone?.()
      },
    })
  }

  return (
    <div
      style={{
        padding: 12,
        marginBottom: 8,
        background: '#fafafa',
        border: '1px solid #f0f0f0',
        borderRadius: 6,
      }}
    >
      <Space wrap>
        <span>
          <strong>{ticketIds.length}</strong> {t('ticketAction.selected')}
        </span>
        <Select
          placeholder={t('ticketAction.setStatus')}
          style={{ width: 160 }}
          options={STATUSES.map((s) => ({ label: s, value: s }))}
          onChange={(v) => patchAll({ status: v as TicketStatus })}
        />
        <Select
          placeholder={t('ticketAction.setPriority')}
          style={{ width: 160 }}
          options={PRIORITIES.map((p) => ({ label: p, value: p }))}
          onChange={(v) => patchAll({ priority: v as TicketPriority })}
        />
        {canAssign ? (
          <Select<number[]>
            mode="multiple"
            placeholder={t('ticketAction.setAssignees')}
            style={{ minWidth: 240 }}
            showSearch
            optionFilterProp="label"
            options={users.map((u) => ({ label: u.name, value: u.id }))}
            onChange={(values) => {
              assigneesDraft.current = values
              if (!assigneesOpen.current) applyAssignees()
            }}
            onOpenChange={(open) => {
              assigneesOpen.current = open
              if (!open) applyAssignees()
            }}
            onBlur={applyAssignees}
          />
        ) : (
          me && (
            <>
              {selfButton('assign', toAssign.length, t('ticketAction.alreadyOnAll'))}
              {selfButton('unassign', toUnassign.length, t('ticketAction.onNone'))}
            </>
          )
        )}
        <Button danger icon={<DeleteOutlined />} onClick={confirmDelete}>
          {t('ticketAction.delete')}
        </Button>
        <Button onClick={onClear}>{t('ticketAction.clearSelection')}</Button>
      </Space>
    </div>
  )
}
