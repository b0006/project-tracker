// Why the plan preview skipped a ticket (UI-SPEC "Skip reason map"). 1:1 with the reasons
// `cycle_service.plan_cycle` returns; an unknown reason still reads as a plain "Skipped.".
const SKIP_REASON_COPY: Record<string, string> = {
  ticket_closed: 'Already closed.',
  already_in_cycle: 'Already in this cycle.',
  not_in_cycle: 'Not in this cycle.',
  in_current_cycle: "In this week's cycle. It carries over on its own if it's unfinished.",
  not_found: 'No such ticket.',
}

export const planSkipReasonCopy = (reason: string | null | undefined): string =>
  reason && Object.hasOwn(SKIP_REASON_COPY, reason) ? SKIP_REASON_COPY[reason] : 'Skipped.'
