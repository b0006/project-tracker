import { useId, useImperativeHandle, useRef, useState, type Ref } from 'react'
import { App, Button, Flex, Grid, Input, Typography, theme } from 'antd'
import type { TextAreaRef } from 'antd/es/input/TextArea'
import { CarryOutOutlined, PullRequestOutlined, SyncOutlined } from '@ant-design/icons'
import {
  useLazyGetMyReportQuery,
  useRegenerateReportMutation,
  type Report,
  type ReportSections,
  type SubmitResult,
} from '@/entities/Report'
import { formatDayShort } from '@/entities/Daily'
import { TicketKey } from '@/entities/Ticket'
import { errorMessage, getErrorCode, getErrorKeys } from '@/shared/api'
import { getRouteTicket } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { safeGithubUrl } from '@/shared/lib/safeGithubUrl'
import { ReportTooLongAlert, StaleDraftAlert, UnknownKeysAlert } from './ReportAlerts'
import { SubmitReportModal, type SubmitRequest } from './SubmitReportModal'
import { sectionsOf, useReportAutosave, type SaveStatus } from './useReportAutosave'

const { Title, Text } = Typography

/** The limits the server enforces on submit (D-09). The UI shows them and never truncates. */
const SECTION_MAX = 4000
const TOTAL_MAX = 10000
/** The total line appears only once the report gets close to its limit. */
const TOTAL_SHOW_FROM = 9000

/** One hint row on one line, cut with an ellipsis. */
const hintTextStyle = {
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
} as const

const fmt = (n: number) => n.toLocaleString('en-US')

type Field = keyof ReportSections

interface SectionSpec {
  field: Field
  title: string
  /** English helper line; «Сложности» shows the server's `problems_hint` instead. */
  helper?: string
  /** Russian format hint for an empty section; «Сложности» has none (D-04). */
  placeholder?: string
}

// The section titles mirror the channel's Russian headings in both languages (the report text is
// copied into «Еженедельные отчёты»); the helpers and placeholders follow the UI language.
const reportSectionsSpecs = (t: ReturnType<typeof useLanguageContext>['t']): SectionSpec[] => [
  {
    field: 'done',
    title: t('report.sectionDone'),
    helper: t('report.doneHelper'),
    placeholder: t('report.donePlaceholder'),
  },
  {
    field: 'planned',
    title: t('report.sectionPlanned'),
    helper: t('report.plannedHelper'),
    placeholder: t('report.plannedPlaceholder'),
  },
  { field: 'problems', title: t('report.sectionProblems') },
]

// The same `UL-n` tokens the server checks (case-insensitive), compared upper-cased.
const KEY_RE = /UL-\d+/gi
const holdsAnyKey = (text: string, keys: Set<string>) =>
  (text.match(KEY_RE) ?? []).some((k) => keys.has(k.toUpperCase()))

/** A submit answer the editor shows next to the textareas (UI-SPEC U7). */
type Problem =
  | { code: 'unknown_ticket_keys'; error: unknown }
  | { code: 'report_too_long'; error: unknown }
  | { code: 'problems_required' }

export interface ReportEditorHandle {
  /** Saves pending edits; the page awaits it before switching weeks. Resolves true when the
   * server holds the text on screen, false when leaving now would drop unsaved words (a failed
   * save, or autosave paused by a conflict). */
  flush: () => Promise<boolean>
}

interface Props {
  report: Report
  /** The `cycle` argument the page loaded the report with (`current`, `previous` or a key). */
  cycle: string
  /** Each newer copy of the report the editor holds (a save, a submit, a regenerate). */
  onReportChange?: (report: Report) => void
  /** The week turned read-only under the member (409 `cycle_read_only`): refetch the page. */
  onReadOnly?: () => void
  ref?: Ref<ReportEditorHandle>
}

const SaveStatusLine = ({ status, savedAt }: { status: SaveStatus; savedAt: string | null }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const text =
    status === 'saving'
      ? t('report.saving')
      : status === 'saved' && savedAt
        ? t('report.savedAt', { timestamp: formatTimestamp(savedAt, undefined, undefined, language) })
        : status === 'error'
          ? t('report.saveError')
          : ''
  return (
    <div
      aria-live="polite"
      style={{
        fontSize: token.fontSizeSM,
        color: status === 'error' ? token.colorError : token.colorTextSecondary,
        minHeight: token.fontSizeSM * token.lineHeightSM,
      }}
    >
      {text}
    </div>
  )
}

const submittedLine = (r: Report, language: Language): string | null => {
  const s = r.latest_submission
  if (!s) return null
  const at = formatTimestamp(s.submitted_at, undefined, undefined, language)
  if (r.status === 'edited_after_submit') {
    return translate(language, 'report.submittedEditedNow', { timestamp: at })
  }
  return s.version >= 2
    ? translate(language, 'report.submittedVersion', { timestamp: at, version: s.version })
    : translate(language, 'report.submittedSimple', { timestamp: at })
}

/**
 * The member's report for an editable week (D-04, D-05, D-08..D-10; UI-SPEC "My report",
 * Interaction Contract 2): the three sections with the server's draft, autosave keyed on
 * `revision`, Regenerate from activity behind a danger confirm, and Submit report through the
 * preview. Every server answer has a visible state, and none of them throws the member's text
 * away: refetches never overwrite it, a conflict pauses saving and offers Copy my text first,
 * and the limits are shown, never enforced by truncating.
 */
export const ReportEditor = ({ report, cycle, onReportChange, onReadOnly, ref }: Props) => {
  const { message, modal } = App.useApp()
  const { language, t } = useLanguageContext()
  const sections = reportSectionsSpecs(t)
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const phone = !screens.md
  const baseId = useId()
  const problemsRef = useRef<TextAreaRef>(null)
  const [values, setValues] = useState<ReportSections>(() => sectionsOf(report))
  // The newest server copy (initial load, then each save, submit or regenerate): the status,
  // the hints and the latest submission come from here.
  const [latest, setLatest] = useState<Report>(report)
  const [problem, setProblem] = useState<Problem | null>(null)
  // The submit flow (flush → preview → confirm or Back to editing) freezes the textareas and the
  // autosave timer, so the request is built from the text on screen after the flush and the
  // applied submit never meets newer, unsent words (UI1-CR-02). The ref refuses a change that
  // lands before the read-only render.
  const [submitting, setSubmitting] = useState(false)
  const submittingRef = useRef(false)
  const [regenerateReport] = useRegenerateReportMutation()
  const [fetchReport, { isFetching: reloading }] = useLazyGetMyReportQuery()
  const reportId = report.id ?? 0

  const adopt = (next: Report) => {
    setLatest(next)
    onReportChange?.(next)
  }

  const readOnly = () => {
    message.error(errorMessage('cycle_read_only', language))
    onReadOnly?.()
  }

  const copySections = async (sectionsToCopy: ReportSections) => {
    const text = sections.map((s) => `${s.title}\n${sectionsToCopy[s.field]}`).join('\n\n')
    try {
      await navigator.clipboard.writeText(text)
      message.success(t('report.textCopied'))
    } catch {
      message.error(t('report.copyFailed'))
    }
  }

  // The editor is gone, so the toast carries the text (UI1-WR-01).
  const leftUnsaved = (pending: ReportSections) => {
    const key = `report-unsaved-${reportId}`
    message.error({
      key,
      duration: 0,
      content: (
        <Flex component="span" align="center" gap={8} wrap style={{ display: 'inline-flex' }}>
          <span>{t('report.leftUnsaved')}</span>
          <Button
            size="small"
            onClick={() => {
              message.destroy(key)
              void copySections(pending)
            }}
          >
            {t('report.copyMyText')}
          </Button>
        </Flex>
      ),
    })
  }

  const autosave = useReportAutosave({
    report,
    values,
    onSaved: adopt,
    onReadOnly: readOnly,
    onLeftUnsaved: leftUnsaved,
  })

  const { flush: flushAutosave, isSaved } = autosave
  useImperativeHandle(
    ref,
    () => ({ flush: async () => (await flushAutosave()) || isSaved() }),
    [flushAutosave, isSaved],
  )

  /** Starts over from a server copy: its texts replace the textareas, its revision is current. */
  const replaceWith = (fresh: Report) => {
    autosave.reset(fresh, fresh.revision)
    setValues(sectionsOf(fresh))
    setProblem(null)
    adopt(fresh)
  }

  const setField = (field: Field, text: string) => {
    if (submittingRef.current) return
    setValues((v) => ({ ...v, [field]: text }))
  }

  const startSubmit = () => {
    submittingRef.current = true
    setSubmitting(true)
    autosave.pause()
    setProblem(null)
  }

  const endSubmit = () => {
    submittingRef.current = false
    setSubmitting(false)
    autosave.resume()
  }

  // Preview, confirm and regenerate errors all land here, in the editor (never in the modal).
  const handleError = (e: unknown) => {
    const code = getErrorCode(e)
    if (code === 'unknown_ticket_keys') setProblem({ code, error: e })
    else if (code === 'report_too_long') setProblem({ code, error: e })
    else if (code === 'problems_required') {
      setProblem({ code })
      problemsRef.current?.focus()
    } else if (code === 'stale_draft') autosave.markStale()
    else if (code === 'cycle_read_only') readOnly()
    else message.error(errorMessage(code, language))
  }

  const handleSubmitted = (result: SubmitResult, request: SubmitRequest) => {
    const again = latest.latest_submission !== null
    // The textareas keep what they show; the server now holds the submitted sections.
    autosave.reset(request.sections, result.revision, { replaceValues: false })
    const submittedAt = result.submitted_at ?? new Date().toISOString()
    adopt({
      ...latest,
      ...request.sections,
      revision: result.revision,
      status: 'submitted',
      submitted_at: submittedAt,
      latest_submission: {
        ...request.sections,
        version: result.version ?? (latest.latest_submission?.version ?? 0) + 1,
        submitted_at: submittedAt,
        rendered_text: result.rendered_text,
      },
    })
    message.success(
      again
        ? t('report.updatedSubmittedToast', { cycleKey: report.cycle.key })
        : t('report.submittedToast', { cycleKey: report.cycle.key }),
    )
  }

  const regenerate = async () => {
    if (submittingRef.current) return
    await autosave.flush()
    modal.confirm({
      title: t('report.rebuildTitle'),
      content: t('report.rebuildBody'),
      okText: t('report.rebuildOk'),
      okButtonProps: { danger: true },
      cancelText: t('report.keepMyText'),
      // Returning the promise keeps Rebuild draft loading until the new draft lands.
      // The revision is read at confirm time: a stale one is 409 `stale_draft`, so an edit
      // saved elsewhere since this copy is never discarded.
      onOk: async () => {
        try {
          const reportRegenerateRequest = { revision: autosave.getRevision() }
          replaceWith(await regenerateReport({ reportId, reportRegenerateRequest }).unwrap())
          message.success(t('report.rebuilt'))
        } catch (e: unknown) {
          handleError(e)
        }
      },
    })
  }

  const copyText = () => copySections(values)

  // Reload draft: the server copy (with the revision another writer bumped) replaces local edits.
  const reload = async () => {
    try {
      const fresh = await fetchReport({ cycle }).unwrap()
      if (!fresh.editable || fresh.id !== report.id) {
        onReadOnly?.()
        return
      }
      replaceWith(fresh)
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  const unknownKeys = new Set(
    problem?.code === 'unknown_ticket_keys' ? getErrorKeys(problem.error) : [],
  )
  const problemsMissing = problem?.code === 'problems_required' && values.problems.trim() === ''
  // Optional in the generated type (an additive field): a missing list is no hints.
  const dailyHints = latest.daily_hints ?? []
  const total = values.done.length + values.planned.length + values.problems.length
  const submitted = submittedLine(latest, language)

  const submitButton = (
    <SubmitReportModal
      key="submit"
      reportId={reportId}
      cycleKey={report.cycle.key}
      again={latest.latest_submission !== null}
      block={phone}
      prepare={async () => {
        await autosave.flush()
        return !autosave.isStale()
      }}
      // Read after the flush, from the live text (the textareas are read-only by now).
      getRequest={() => ({ sections: autosave.getValues(), revision: autosave.getRevision() })}
      onStart={startSubmit}
      onEnd={endSubmit}
      onSubmitted={handleSubmitted}
      onError={handleError}
    />
  )
  const regenerateButton = (
    <Button
      key="regenerate"
      block={phone}
      icon={<SyncOutlined />}
      // The submit flow freezes the text; a rebuild in the middle of it would bump the revision
      // under the confirm and fail it with a false stale_draft (R2-WR-03).
      disabled={submitting}
      onClick={() => void regenerate()}
    >
      {t('report.regenerate')}
    </Button>
  )

  return (
    <Flex vertical gap={24} style={{ maxWidth: 880 }}>
      <Flex vertical gap={16}>
        <SaveStatusLine status={autosave.status} savedAt={autosave.savedAt} />
        {autosave.status === 'stale' && (
          <StaleDraftAlert
            onCopy={() => void copyText()}
            onReload={() => void reload()}
            reloading={reloading}
          />
        )}
        {problem?.code === 'unknown_ticket_keys' && <UnknownKeysAlert error={problem.error} />}
        {problem?.code === 'report_too_long' && <ReportTooLongAlert error={problem.error} />}
      </Flex>

      {sections.map((s) => {
        const headingId = `${baseId}-${s.field}-title`
        const helperId = `${baseId}-${s.field}-helper`
        const errorId = `${baseId}-${s.field}-error`
        const isProblems = s.field === 'problems'
        const helper = isProblems ? latest.problems_hint : s.helper
        const fieldError = isProblems && problemsMissing
        const hasError = fieldError || holdsAnyKey(values[s.field], unknownKeys)
        return (
          <Flex vertical gap={4} key={s.field}>
            <Title level={5} id={headingId} style={{ margin: 0 }}>
              {s.title}
            </Title>
            <Text type="secondary" id={helperId} style={{ fontSize: token.fontSizeSM }}>
              {helper}
            </Text>
            <Input.TextArea
              ref={isProblems ? problemsRef : undefined}
              aria-labelledby={headingId}
              aria-describedby={fieldError ? `${helperId} ${errorId}` : helperId}
              aria-invalid={hasError || undefined}
              status={hasError ? 'error' : undefined}
              value={values[s.field]}
              readOnly={submitting}
              placeholder={s.placeholder}
              autoSize={{ minRows: 4, maxRows: 16 }}
              count={{
                show: ({ count }) => `${fmt(count)} / ${fmt(SECTION_MAX)}`,
                max: SECTION_MAX,
              }}
              onChange={(e) => setField(s.field, e.target.value)}
              onBlur={() => void autosave.flush()}
            />
            {fieldError && (
              <div
                id={errorId}
                role="alert"
                style={{ color: token.colorError, fontSize: token.fontSizeSM, marginTop: 16 }}
              >
                {errorMessage('problems_required', language)}
              </div>
            )}
            {isProblems && latest.blocked_hints.length > 0 && (
              <Flex vertical gap={4} style={{ marginTop: fieldError ? 8 : 16 }}>
                <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                  {t('report.blockedHintsTitle')}
                </Text>
                {latest.blocked_hints.map((h) => (
                  <Flex key={h.key} align="center" gap={8} style={{ minWidth: 0 }}>
                    <TicketKey id={0} ticketKey={h.key} />
                    {/* A new tab: there is no in-app navigation blocker for unsaved text. */}
                    <a
                      href={getRouteTicket(h.key)}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={h.title}
                      style={{
                        minWidth: 0,
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {h.title}
                    </a>
                  </Flex>
                ))}
              </Flex>
            )}
            {isProblems && dailyHints.length > 0 && (
              <Flex
                vertical
                gap={4}
                style={{ marginTop: fieldError || latest.blocked_hints.length > 0 ? 8 : 16 }}
              >
                <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                  {t('report.dailyHintsTitle')}
                </Text>
                {/* Display only (D-15): no Insert action, the member's text is never touched. */}
                {dailyHints.map((h, i) => {
                  const line = `${formatDayShort(h.day)} — ${h.text}`
                  return (
                    <Flex key={`${h.day}-${i}`} align="center" gap={8} style={{ minWidth: 0 }}>
                      <CarryOutOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
                      <Text title={line} style={hintTextStyle}>
                        {line}
                      </Text>
                    </Flex>
                  )
                })}
              </Flex>
            )}
            {isProblems && latest.github_hints.length > 0 && (
              <Flex
                vertical
                gap={4}
                style={{
                  marginTop:
                    fieldError || latest.blocked_hints.length > 0 || dailyHints.length > 0 ? 8 : 16,
                }}
              >
                <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
                  {t('report.githubHintsTitle')}
                </Text>
                {/* Suggestions only (D-27): the member's text is never touched. React text only. */}
                {latest.github_hints.map((h, i) => {
                  const href = safeGithubUrl(h.url)
                  return (
                    <Flex key={`${i}-${h.text}`} align="center" gap={8} style={{ minWidth: 0 }}>
                      <PullRequestOutlined aria-hidden style={{ color: token.colorTextSecondary }} />
                      {href ? (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          title={`${h.text}${t('ticket.devOpensGithub')}`}
                          style={hintTextStyle}
                        >
                          {h.text}
                        </a>
                      ) : (
                        <Text title={h.text} style={hintTextStyle}>
                          {h.text}
                        </Text>
                      )}
                    </Flex>
                  )
                })}
              </Flex>
            )}
          </Flex>
        )
      })}

      <Flex vertical gap={8} style={{ marginTop: 8 }}>
        {total > TOTAL_SHOW_FROM && (
          <Text
            style={{
              fontSize: token.fontSizeSM,
              color: total > TOTAL_MAX ? token.colorError : token.colorTextSecondary,
            }}
          >
            {t('report.total', { count: fmt(total), max: fmt(TOTAL_MAX) })}
          </Text>
        )}
        {submitted && <Text type="secondary">{submitted}</Text>}
        <Flex vertical={phone} justify="flex-end" gap={8}>
          {phone ? [submitButton, regenerateButton] : [regenerateButton, submitButton]}
        </Flex>
      </Flex>
    </Flex>
  )
}
