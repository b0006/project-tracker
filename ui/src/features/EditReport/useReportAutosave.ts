import { useCallback, useEffect, useRef, useState, type RefObject } from 'react'
import { useSaveReportMutation, type Report, type ReportSections } from '@/entities/Report'
import { getErrorCode } from '@/shared/api'

/** UI-SPEC U3: a save goes out 1500 ms after the last keystroke (and at once on blur). */
export const AUTOSAVE_DELAY_MS = 1500

/**
 * `idle` before the first save, `saving` while one is on the wire, `saved` after it landed,
 * `error` when it failed (the text stays, the next keystroke retries), `stale` after a 409
 * `stale_draft` (saving pauses until the draft is reloaded).
 */
export type SaveStatus = 'idle' | 'saving' | 'saved' | 'error' | 'stale'

export const sectionsOf = (r: ReportSections): ReportSections => ({
  done: r.done,
  planned: r.planned,
  problems: r.problems,
})

type Timer = ReturnType<typeof setTimeout>

const stopTimer = (timer: RefObject<Timer | null>) => {
  if (timer.current !== null) {
    clearTimeout(timer.current)
    timer.current = null
  }
}

const same = (a: ReportSections, b: ReportSections) =>
  a.done === b.done && a.planned === b.planned && a.problems === b.problems

interface Options {
  /** The report as loaded: its id, revision and texts are where saving starts. */
  report: Report
  /** The three sections as the member has them right now. */
  values: ReportSections
  /** Each successful save's response (the status may have flipped to edited-after-submit). */
  onSaved?: (report: Report) => void
  /** A 409 `cycle_read_only`: the week can no longer be changed. */
  onReadOnly?: () => void
  /** The editor unmounted with text the server does not hold (the last save failed, or saving
   * was paused by a conflict): the caller can still hand the text back to the member. */
  onLeftUnsaved?: (values: ReportSections) => void
}

/**
 * Autosave for the report editor (UI-SPEC Interaction Contract 2, RESEARCH Pitfall 7): every
 * save sends all three sections with the current `revision`, and the response's revision
 * replaces it. One save is in flight at a time; edits made during a save get exactly one
 * follow-up save once it lands. A `stale_draft` stops saving until `reset` (Reload draft), so
 * the member's text is never overwritten and never silently dropped.
 */
export const useReportAutosave = ({
  report,
  values,
  onSaved,
  onReadOnly,
  onLeftUnsaved,
}: Options) => {
  const [saveReport] = useSaveReportMutation()
  const reportId = report.id ?? 0
  const [status, setStatus] = useState<SaveStatus>('idle')
  const [savedAt, setSavedAt] = useState<string | null>(null)
  const [revision, setRevisionState] = useState(report.revision)
  // What the server holds, as state for rendering (dirty, the leave guard) and as a ref for the
  // save loop, which runs outside render.
  const [saved, setSaved] = useState<ReportSections>(() => sectionsOf(report))
  const savedRef = useRef<ReportSections>(sectionsOf(report))
  const valuesRef = useRef<ReportSections>(values)
  const revisionRef = useRef(report.revision)
  const staleRef = useRef(false)
  // The submit flow (flush → preview → confirm or cancel) holds the textareas read-only and the
  // timer off, so the request is built from the text on screen (UI1-CR-02).
  const pausedRef = useRef(false)
  const timerRef = useRef<Timer | null>(null)
  const runningRef = useRef<Promise<boolean> | null>(null)
  const callbacks = useRef({ onSaved, onReadOnly, onLeftUnsaved })

  useEffect(() => {
    callbacks.current = { onSaved, onReadOnly, onLeftUnsaved }
  })

  const saveOnce = useCallback(async (): Promise<boolean> => {
    const snapshot = valuesRef.current
    setStatus('saving')
    try {
      const res = await saveReport({
        reportId,
        reportSaveRequest: { ...snapshot, revision: revisionRef.current },
      }).unwrap()
      revisionRef.current = res.revision
      savedRef.current = snapshot
      setRevisionState(res.revision)
      setSaved(snapshot)
      setSavedAt(res.updated_at ?? new Date().toISOString())
      setStatus('saved')
      callbacks.current.onSaved?.(res)
      return true
    } catch (e: unknown) {
      const code = getErrorCode(e)
      if (code === 'stale_draft') {
        staleRef.current = true
        setStatus('stale')
      } else if (code === 'cycle_read_only') {
        // The week closed under us: stop saving, the page re-renders read-only.
        staleRef.current = true
        setStatus('idle')
        callbacks.current.onReadOnly?.()
      } else {
        setStatus('error')
      }
      return false
    }
  }, [saveReport, reportId])

  // Saves until the server holds what the member has (one follow-up per batch of edits made
  // during a save), and stops at the first failure: a network error waits for the next
  // keystroke, a conflict waits for Reload draft.
  const drain = useCallback(async (): Promise<boolean> => {
    while (!staleRef.current && !same(valuesRef.current, savedRef.current)) {
      if (!(await saveOnce())) return false
    }
    return !staleRef.current
  }, [saveOnce])

  /** Saves now (blur, before Submit, Regenerate or a week switch) and resolves once nothing is
   * pending: true when the server holds the text, false after a failure or a conflict. */
  const flush = useCallback((): Promise<boolean> => {
    stopTimer(timerRef)
    if (!runningRef.current) {
      runningRef.current = drain().finally(() => {
        runningRef.current = null
      })
    }
    return runningRef.current
  }, [drain])

  // Arms the 1500 ms timer when the text differs from what the server holds.
  const schedule = useCallback(() => {
    stopTimer(timerRef)
    if (pausedRef.current || staleRef.current || same(valuesRef.current, savedRef.current)) return
    timerRef.current = setTimeout(() => void flush(), AUTOSAVE_DELAY_MS)
  }, [flush])

  useEffect(() => {
    valuesRef.current = values
    schedule()
  }, [values, schedule])

  // Leaving the page inside the app cannot be blocked (no data router), so unsaved text is sent
  // on unmount instead of waiting for the timer, also after a failed save (UI1-WR-01). It goes
  // through `flush`, so a save already on the wire is awaited and never doubled with the same
  // revision. If the server still does not hold the text, the caller gets it back.
  useEffect(
    () => () => {
      stopTimer(timerRef)
      if (same(valuesRef.current, savedRef.current)) return
      const done = staleRef.current ? Promise.resolve(false) : flush()
      void done.then((ok) => {
        if (!ok && !same(valuesRef.current, savedRef.current)) {
          callbacks.current.onLeftUnsaved?.(valuesRef.current)
        }
      })
    },
    [flush],
  )

  const dirty = !same(values, saved)
  const guard = dirty || status === 'saving' || status === 'error'

  // The browser's own "leave site?" prompt, only while something could be lost.
  useEffect(() => {
    if (!guard) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault()
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [guard])

  /** The revision the next request must carry (read at call time, never from a stale render). */
  const getRevision = useCallback(() => revisionRef.current, [])

  /** Takes a revision from a submit response. */
  const setRevision = useCallback((next: number) => {
    revisionRef.current = next
    setRevisionState(next)
  }, [])

  /** Starts over from a server copy (Reload draft, Regenerate, an applied submit): its texts
   * are what the server holds, its revision is current, and saving resumes. With
   * `replaceValues: false` (an applied submit) the text on screen stays what the editor shows;
   * if it differs from what was submitted, it is saved as usual. */
  const reset = useCallback(
    (sections: ReportSections, nextRevision: number, { replaceValues = true } = {}) => {
      stopTimer(timerRef)
      const copy = sectionsOf(sections)
      savedRef.current = copy
      if (replaceValues) valuesRef.current = copy
      revisionRef.current = nextRevision
      staleRef.current = false
      setSaved(copy)
      setRevisionState(nextRevision)
      setStatus((s) => (s === 'stale' || s === 'error' ? 'idle' : s))
      schedule()
    },
    [schedule],
  )

  /** The text as the member has it right now (read at call time, never from a stale render). */
  const getValues = useCallback(() => valuesRef.current, [])

  /** Holds the timer off (the submit flow); `flush` still saves on demand. */
  const pause = useCallback(() => {
    pausedRef.current = true
    stopTimer(timerRef)
  }, [])

  /** Ends a pause; anything still unsaved is scheduled as usual. */
  const resume = useCallback(() => {
    pausedRef.current = false
    schedule()
  }, [schedule])

  /** True when the server holds the text on screen (nothing would be lost by leaving). */
  const isSaved = useCallback(() => same(valuesRef.current, savedRef.current), [])

  /** True while saving is paused by a conflict (or a week that turned read-only). */
  const isStale = useCallback(() => staleRef.current, [])

  /** A 409 `stale_draft` from a submit: pause saving exactly like an autosave conflict. */
  const markStale = useCallback(() => {
    stopTimer(timerRef)
    staleRef.current = true
    setStatus('stale')
  }, [])

  return {
    status,
    savedAt,
    revision,
    dirty,
    flush,
    getRevision,
    getValues,
    setRevision,
    reset,
    pause,
    resume,
    markStale,
    isStale,
    isSaved,
  }
}
