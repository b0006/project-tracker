import { useId, useImperativeHandle, useState, type Ref } from 'react'
import { App, Flex, Input, Typography, theme } from 'antd'
import type { Report, ReportSections, SubmitResult } from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { SubmitReportModal, type SubmitRequest } from './SubmitReportModal'
import { sectionsOf, useReportAutosave, type SaveStatus } from './useReportAutosave'

const { Title, Text } = Typography

/** The per-section limit the server enforces on submit (D-09). The UI only shows it. */
const SECTION_MAX = 4000

type Field = keyof ReportSections

interface SectionSpec {
  field: Field
  title: string
  /** English helper line; «Сложности» shows the server's `problems_hint` instead. */
  helper?: string
  /** Russian format hint for an empty section; «Сложности» has none (D-04). */
  placeholder?: string
}

const SECTIONS: SectionSpec[] = [
  {
    field: 'done',
    title: 'Что сделано',
    helper: 'Built from your activity this week, one line per ticket. Edit it freely.',
    placeholder: '- UL-12 Что сделали',
  },
  {
    field: 'planned',
    title: 'Что планируем',
    helper: 'What you plan next, one line per ticket.',
    placeholder: '- UL-15 Что дальше',
  },
  { field: 'problems', title: 'Сложности' },
]

export interface ReportEditorHandle {
  /** Saves pending edits; the page awaits it before switching weeks. */
  flush: () => Promise<boolean>
}

interface Props {
  report: Report
  /** Each newer copy of the report the editor holds (a save, a submit), for the page's tag. */
  onReportChange?: (report: Report) => void
  /** The week turned read-only under the member (409 `cycle_read_only`): refetch the page. */
  onReadOnly?: () => void
  ref?: Ref<ReportEditorHandle>
}

const SAVE_ERROR = "Couldn't save. Your text is still here; we'll try again when you type."

const SaveStatusLine = ({ status }: { status: SaveStatus }) => {
  const { token } = theme.useToken()
  const text =
    status === 'saving'
      ? 'Saving…'
      : status === 'saved'
        ? 'Saved'
        : status === 'error'
          ? SAVE_ERROR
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

/**
 * The member's report for an editable week (D-04, UI-SPEC "My report", Interaction Contract 2):
 * the three sections with the server's draft, autosave keyed on `revision`, and Submit report
 * through the preview. The editor owns its text between loads: refetches of the report never
 * overwrite what the member typed. Report text is shown exactly as the server sent it.
 */
export const ReportEditor = ({ report, onReportChange, onReadOnly, ref }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const baseId = useId()
  const [values, setValues] = useState<ReportSections>(() => sectionsOf(report))
  // The newest server copy (initial load, then each save or submit): status, hints, submission.
  const [latest, setLatest] = useState<Report>(report)

  const adopt = (next: Report) => {
    setLatest(next)
    onReportChange?.(next)
  }

  const autosave = useReportAutosave({
    report,
    values,
    onSaved: adopt,
    onReadOnly: () => {
      message.error(errorMessage('cycle_read_only'))
      onReadOnly?.()
    },
  })

  useImperativeHandle(ref, () => ({ flush: autosave.flush }), [autosave.flush])

  const setField = (field: Field, text: string) => setValues((v) => ({ ...v, [field]: text }))

  const handleSubmitError = (e: unknown) => {
    const code = getErrorCode(e)
    if (code === 'stale_draft') {
      autosave.markStale()
      return
    }
    message.error(errorMessage(code))
    if (code === 'cycle_read_only') onReadOnly?.()
  }

  const handleSubmitted = (result: SubmitResult, request: SubmitRequest) => {
    const again = latest.latest_submission !== null
    autosave.reset(request.sections, result.revision)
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
        ? `Updated report submitted for ${report.cycle.key}.`
        : `Report submitted for ${report.cycle.key}.`,
    )
  }

  return (
    <Flex vertical gap={24} style={{ maxWidth: 880 }}>
      <SaveStatusLine status={autosave.status} />

      {SECTIONS.map((s) => {
        const headingId = `${baseId}-${s.field}-title`
        const helperId = `${baseId}-${s.field}-helper`
        const helper = s.field === 'problems' ? latest.problems_hint : s.helper
        return (
          <Flex vertical gap={4} key={s.field}>
            <Title level={5} id={headingId} style={{ margin: 0 }}>
              {s.title}
            </Title>
            <Text type="secondary" id={helperId} style={{ fontSize: token.fontSizeSM }}>
              {helper}
            </Text>
            <Input.TextArea
              aria-labelledby={headingId}
              aria-describedby={helperId}
              value={values[s.field]}
              placeholder={s.placeholder}
              autoSize={{ minRows: 4, maxRows: 16 }}
              count={{
                show: ({ count }) =>
                  `${count.toLocaleString('en-US')} / ${SECTION_MAX.toLocaleString('en-US')}`,
                max: SECTION_MAX,
              }}
              onChange={(e) => setField(s.field, e.target.value)}
              onBlur={() => void autosave.flush()}
            />
          </Flex>
        )
      })}

      <Flex justify="flex-end" gap={8} wrap style={{ marginTop: 8 }}>
        <SubmitReportModal
          reportId={report.id ?? 0}
          cycleKey={report.cycle.key}
          again={latest.latest_submission !== null}
          prepare={async () => {
            await autosave.flush()
            return !autosave.isStale()
          }}
          getRequest={() => ({ sections: values, revision: autosave.getRevision() })}
          onSubmitted={handleSubmitted}
          onError={handleSubmitError}
        />
      </Flex>
    </Flex>
  )
}
