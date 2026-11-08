import type { PhaseDetail } from '@/entities/Phase'
import { plural } from '@/shared/lib/plural'

/**
 * The mark-done confirm (D-06, UI-SPEC "Status change"), shared by the status Select and the
 * editor's save: marking a phase Done while it still has open tickets asks first. Reopening, or
 * a phase with no open tickets, never asks.
 */
export const needsMarkDoneConfirm = (
  loaded: Pick<PhaseDetail, 'status' | 'progress'>,
  nextStatus: string | null | undefined,
): boolean =>
  nextStatus === 'DONE' && loaded.status !== 'DONE' && loaded.progress.open_tickets > 0

/** The confirm's copy for `modal.confirm`; the caller adds `onOk` (and `onCancel`). */
export const markDoneConfirm = (num: string, openTickets: number) => ({
  title: `Mark phase ${num} done with ${plural(openTickets, 'open ticket')}?`,
  content: `They stay in phase ${num} with their current status. Move them to a later phase or close them when you can.`,
  okText: 'Mark phase done',
  cancelText: 'Keep phase open',
})
