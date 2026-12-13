import { OPEN_TICKET_FORMS, type PhaseDetail } from '@/entities/Phase'
import type { Language } from '@/shared/const/languages'
import { counted, translate } from '@/shared/lib/i18n'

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
export const markDoneConfirm = (num: string, openTickets: number, language: Language = 'en') => ({
  title: translate(language, 'phase.markDoneTitle', {
    num,
    count: counted(openTickets, language, OPEN_TICKET_FORMS),
  }),
  content: translate(language, 'phase.markDoneContent', { num }),
  okText: translate(language, 'phase.markDoneOk'),
  cancelText: translate(language, 'phase.markDoneCancel'),
})
