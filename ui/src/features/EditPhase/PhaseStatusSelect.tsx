import { useState } from 'react'
import { App, Grid, Select } from 'antd'
import {
  phaseStatusWord,
  useUpdatePhaseMutation,
  type PhaseDetail,
} from '@/entities/Phase'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { markDoneConfirm, needsMarkDoneConfirm } from './markDoneConfirm'

const STATUSES = ['TODO', 'IN_PROGRESS', 'DONE'] as const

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
 * The PATCH answer is the updated phase, and `updatePhase` writes it into the cached phase at
 * once (`entities/Phase` cacheTags), so `phase.revision` is already the new one when the lead
 * changes the status again before the refetch lands (05.2 ui R2 WR-03).
 */
export const PhaseStatusSelect = ({ phase }: Props) => {
  const { message, modal } = App.useApp()
  const screens = Grid.useBreakpoint()
  const { language, t } = useLanguageContext()
  const OPTIONS = STATUSES.map((value) => ({ value, label: phaseStatusWord(value, language) }))
  const [updatePhase, { isLoading }] = useUpdatePhaseMutation()
  // The status on its way to the server, shown while the request runs.
  const [sending, setSending] = useState<string | null>(null)
  const value = sending ?? phase.status
  const { num, revision } = phase

  const send = async (status: string) => {
    setSending(status)
    try {
      await updatePhase({ num, phasePatch: { status, revision } }).unwrap()
      message.success(
        status === 'DONE'
          ? t('phase.statusToastDone', { num })
          : t('phase.statusToastNow', { num, word: phaseStatusWord(status, language) }),
      )
    } catch (error) {
      const code = getErrorCode(error)
      if (code === 'stale_phase') message.warning(t('phase.selectStale'))
      else message.error(errorMessage(code, language))
    } finally {
      setSending(null)
    }
  }

  const onChange = (status: string) => {
    // The confirm reads the status the Select shows, not an older one (05.2 ui R2 WR-02).
    if (needsMarkDoneConfirm({ ...phase, status: value }, status)) {
      modal.confirm({
        ...markDoneConfirm(num, phase.progress.open_tickets, language),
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
      aria-label={t('phase.statusAria')}
      value={value}
      options={OPTIONS}
      onChange={onChange}
      loading={isLoading}
      disabled={isLoading}
      style={{ width: screens.md ? 160 : '100%' }}
    />
  )
}
