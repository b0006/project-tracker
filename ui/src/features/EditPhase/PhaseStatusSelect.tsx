import { useState } from 'react'
import { App, Grid, Select } from 'antd'
import { PHASE_STATUS_WORD, useUpdatePhaseMutation, type PhaseDetail } from '@/entities/Phase'
import { errorMessage, getErrorCode } from '@/shared/api'
import { markDoneConfirm, needsMarkDoneConfirm } from './markDoneConfirm'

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
 *
 * The PATCH answer is the updated phase: its revision is what the next change sends until the
 * refetch brings a newer one. Sending `phase.revision` in that window would be refused as a
 * false `stale_phase` for the lead's own quick second change.
 */
export const PhaseStatusSelect = ({ phase }: Props) => {
  const { message, modal } = App.useApp()
  const screens = Grid.useBreakpoint()
  const [updatePhase, { isLoading }] = useUpdatePhaseMutation()
  // The status on its way to the server, shown while the request runs.
  const [sending, setSending] = useState<string | null>(null)
  // The last successful answer. It wins over the cached phase until the refetch catches up, so a
  // success never flickers back to the old value and the next change sends the new revision.
  const [saved, setSaved] = useState<{ status: string; revision: number } | null>(null)
  const ahead = saved !== null && saved.revision > phase.revision ? saved : null
  const value = sending ?? ahead?.status ?? phase.status
  const revision = ahead?.revision ?? phase.revision
  const { num } = phase

  const send = async (status: string) => {
    setSending(status)
    try {
      const result = await updatePhase({ num, phasePatch: { status, revision } }).unwrap()
      setSaved({ status: result.status, revision: result.revision })
      message.success(
        status === 'DONE' ? `Phase ${num} is done.` : `Phase ${num} is now ${PHASE_STATUS_WORD[status]}.`,
      )
    } catch (error) {
      const code = getErrorCode(error)
      if (code === 'stale_phase') message.warning(STALE)
      else message.error(errorMessage(code))
    } finally {
      setSending(null)
    }
  }

  const onChange = (status: string) => {
    if (needsMarkDoneConfirm(phase, status)) {
      modal.confirm({
        ...markDoneConfirm(num, phase.progress.open_tickets),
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
