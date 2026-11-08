import { useState } from 'react'
import { App, Grid, Select } from 'antd'
import { PHASE_STATUS_WORD, useUpdatePhaseMutation, type PhaseDetail } from '@/entities/Phase'
import { errorMessage, getErrorCode } from '@/shared/api'
import { plural } from '@/shared/lib/plural'

const STATUSES = ['TODO', 'IN_PROGRESS', 'DONE'] as const
const OPTIONS = STATUSES.map((value) => ({ value, label: PHASE_STATUS_WORD[value] }))

const STALE =
  "Someone else changed this phase. It's reloaded; set the status again if you still need to."

interface Props {
  phase: PhaseDetail
}

/**
 * The lead's quick status control on a numbered phase (D-08, UI-SPEC Contract 5, U14): a change
 * PATCHes `{status, revision}` at once, like the ticket sidebar. Marking a phase Done while it has
 * open tickets asks first (D-06, U22); Keep phase open leaves the Select on the old status and
 * sends nothing. Reopening never asks. A `stale_phase` answer warns, and the phase refetches
 * through its cache tag (the update invalidates `Phase` whether it succeeds or fails), so the
 * Select then shows the server's status.
 */
export const PhaseStatusSelect = ({ phase }: Props) => {
  const { message, modal } = App.useApp()
  const screens = Grid.useBreakpoint()
  const [updatePhase, { isLoading }] = useUpdatePhaseMutation()
  // The status being sent, for the revision it was sent against: once the refetch brings a new
  // revision the server's status shows, so a success never flickers back to the old value.
  const [sent, setSent] = useState<{ status: string; revision: number } | null>(null)
  const value = sent && sent.revision === phase.revision ? sent.status : phase.status
  const { num } = phase

  const send = async (status: string) => {
    setSent({ status, revision: phase.revision })
    try {
      await updatePhase({ num, phasePatch: { status, revision: phase.revision } }).unwrap()
      message.success(
        status === 'DONE' ? `Phase ${num} is done.` : `Phase ${num} is now ${PHASE_STATUS_WORD[status]}.`,
      )
    } catch (error) {
      setSent(null)
      const code = getErrorCode(error)
      if (code === 'stale_phase') message.warning(STALE)
      else message.error(errorMessage(code))
    }
  }

  const onChange = (status: string) => {
    const open = phase.progress.open_tickets
    if (status === 'DONE' && phase.status !== 'DONE' && open > 0) {
      modal.confirm({
        title: `Mark phase ${num} done with ${plural(open, 'open ticket')}?`,
        content: `They stay in phase ${num} with their current status. Move them to a later phase or close them when you can.`,
        okText: 'Mark phase done',
        cancelText: 'Keep phase open',
        onOk: () => {
          void send('DONE')
        },
      })
      return
    }
    void send(status)
  }

  return (
    <Select
      aria-label="Phase status"
      value={value}
      options={OPTIONS}
      onChange={onChange}
      loading={isLoading}
      disabled={isLoading}
      style={{ width: screens.md ? 160 : '100%' }}
    />
  )
}
