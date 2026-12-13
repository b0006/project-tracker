import { useRef, useState } from 'react'
import { Alert, Button, Flex, Modal, Skeleton, Typography, Upload, theme } from 'antd'
import { ImportOutlined, InboxOutlined } from '@ant-design/icons'
import { useImportTzMutation, type TzImportReport } from '@/entities/TzItem'
import { errorMessage, getErrorCode, getErrorExtra, hasErrorCopy } from '@/shared/api'
import type { Language } from '@/shared/const/languages'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { ImportTzPreview, ImportTzProblems, ImportTzResult } from './ImportTzPreview'
import {
  isJsonObject,
  isNothingNew,
  problemList,
  problemsTruncated,
  type ImportProblem,
} from './importTzReport'

const { Text, Paragraph } = Typography

// The server's cap (05.3-05, the 2 MB file cap): a bigger file never leaves the browser.
const MAX_FILE_BYTES = 2_097_152

/**
 * The steps (UI-SPEC Contract 5, the 5.2 Import roadmap contract). The parsed document lives only
 * in this component (a ref beside the step): it is never written to storage or the URL
 * (T-05.3-33), Apply sends the very document the preview checked, and closing drops it at once.
 */
type Step =
  // `problem`: why the last file was refused before (or, for 413, by) the server.
  | { kind: 'pick'; problem?: FileProblem }
  | { kind: 'checking'; filename: string }
  // `applyError`: the last Apply failed for a reason other than the file (nothing was written);
  // the line that says why.
  | {
      kind: 'preview'
      filename: string
      report: TzImportReport
      applyError?: string
    }
  | { kind: 'applying'; filename: string; report: TzImportReport }
  | { kind: 'result'; report: TzImportReport }
  // `invalid_tz_file` on the preview or the apply, with the server's problems.
  | { kind: 'invalid'; problems: ImportProblem[]; truncated: boolean }
  // The preview failed for another reason; `code` picks the line.
  | { kind: 'checkFailed'; code: string | undefined }

type FileProblem = 'too_large' | 'invalid_json'

// The copy is the roadmap importer's word for word (the ТЗ rides in the roadmap file): reuse its keys.
const FILE_PROBLEM_KEYS: Record<FileProblem, TranslationKey> = {
  too_large: 'roadmap.import.tooLarge',
  invalid_json: 'roadmap.import.invalidJson',
}

const PICK: Step = { kind: 'pick' }

/**
 * Why an Apply failed, after "Nothing was changed.": the code's line when it has one (a lead
 * demoted since the preview, 413), else the connection hint, since a retry may then work.
 */
const applyErrorLine = (
  code: string | undefined,
  t: (key: TranslationKey, params?: Record<string, string | number>) => string,
  language: Language,
): string => {
  if (code === 'payload_too_large') return t('roadmap.import.tooLarge')
  return hasErrorCopy(code) ? errorMessage(code, language) : t('tz.checkConnection')
}

/** The `invalid_tz_file` step from the error body's `errors` (untrusted). */
const invalidStep = (error: unknown): Step => {
  const { errors } = getErrorExtra(error)
  return { kind: 'invalid', problems: problemList(errors), truncated: problemsTruncated(errors) }
}

export interface ImportTzModalProps {
  open: boolean
  onClose: () => void
}

/**
 * The lead's Import ТЗ dialog (D-11, D-12): pick the roadmap file → automatic preview → Apply
 * import → what was created and linked. Nothing is written before Apply, so closing at any step
 * but applying discards everything. No URL import and no paste box (D-12).
 */
export const ImportTzModal = ({ open, onClose }: ImportTzModalProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const [importTz] = useImportTzMutation()
  const [step, setStep] = useState<Step>(PICK)
  // Each pick, Choose another file and close bumps this, so a late answer for an old pick is
  // dropped instead of replacing what the lead sees now.
  const run = useRef(0)
  // The parsed file the shown preview checked (up to 2 MB): set with the preview, dropped on
  // Choose another file, on a refused file and the moment the dialog closes (ui-features IN-04).
  const doc = useRef<object | null>(null)

  // A reopened Modal starts over at the picker.
  const [wasOpen, setWasOpen] = useState(open)
  if (open !== wasOpen) {
    setWasOpen(open)
    if (open) setStep(PICK)
  }

  const applying = step.kind === 'applying'

  const close = () => {
    if (applying) return
    run.current += 1
    doc.current = null
    onClose()
  }

  const chooseAnother = () => {
    run.current += 1
    doc.current = null
    setStep(PICK)
  }

  const preview = async (file: File) => {
    const mine = ++run.current
    const filename = file.name
    // Checked before the file is read, so a huge file never reaches memory (T-05.3-32).
    if (file.size > MAX_FILE_BYTES) {
      setStep({ kind: 'pick', problem: 'too_large' })
      return
    }
    let parsed: unknown
    try {
      parsed = JSON.parse(await file.text())
    } catch {
      parsed = undefined
    }
    if (mine !== run.current) return
    if (!isJsonObject(parsed)) {
      setStep({ kind: 'pick', problem: 'invalid_json' })
      return
    }
    const document = parsed
    setStep({ kind: 'checking', filename })
    try {
      const report = await importTz({ tzImportRequest: { document, apply: false } }).unwrap()
      if (mine !== run.current) return
      doc.current = document
      setStep({ kind: 'preview', filename, report })
    } catch (e) {
      if (mine !== run.current) return
      doc.current = null
      const code = getErrorCode(e)
      if (code === 'invalid_tz_file') {
        setStep(invalidStep(e))
      } else if (code === 'payload_too_large') {
        setStep({ kind: 'pick', problem: 'too_large' })
      } else {
        setStep({ kind: 'checkFailed', code })
      }
    }
  }

  const apply = async () => {
    const document = doc.current
    if (step.kind !== 'preview' || document === null) return
    const { filename, report } = step
    const mine = run.current
    setStep({ kind: 'applying', filename, report })
    try {
      const result = await importTz({ tzImportRequest: { document, apply: true } }).unwrap()
      if (mine !== run.current) return
      doc.current = null
      setStep({ kind: 'result', report: result })
    } catch (e) {
      if (mine !== run.current) return
      // The import is one transaction: a failed apply wrote nothing (05.3-05).
      const code = getErrorCode(e)
      if (code === 'invalid_tz_file') {
        doc.current = null
        setStep(invalidStep(e))
      } else {
        setStep({ kind: 'preview', filename, report, applyError: applyErrorLine(code, t, language) })
      }
    }
  }

  let body
  let footer
  if (step.kind === 'pick') {
    body = (
      <Flex vertical gap={16}>
        {step.problem && <Alert type="error" showIcon title={t(FILE_PROBLEM_KEYS[step.problem])} />}
        <Paragraph style={{ margin: 0 }}>{t('tz.import.intro')}</Paragraph>
        <Upload.Dragger
          accept=".json,application/json"
          maxCount={1}
          multiple={false}
          showUploadList={false}
          // Read in the browser, never uploaded by AntD.
          beforeUpload={(file) => {
            void preview(file)
            return false
          }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined aria-hidden />
          </p>
          <p className="ant-upload-text">{t('roadmap.import.chooseFile')}</p>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            {t('roadmap.import.dropHint')}
          </Text>
        </Upload.Dragger>
      </Flex>
    )
    footer = <Button onClick={close}>{t('roadmap.import.cancel')}</Button>
  } else if (step.kind === 'checking') {
    body = (
      <Flex vertical gap={16}>
        <Text style={{ overflowWrap: 'anywhere' }}>
          {t('roadmap.import.checking', { filename: step.filename })}
        </Text>
        <Skeleton active title={false} paragraph={{ rows: 4 }} />
      </Flex>
    )
    footer = <Button onClick={close}>{t('roadmap.import.cancel')}</Button>
  } else if (step.kind === 'preview' || step.kind === 'applying') {
    body = (
      <Flex vertical gap={16}>
        {step.kind === 'preview' && step.applyError && (
          <Alert
            type="error"
            showIcon
            title={t('roadmap.import.applyErrorTitle')}
            description={t('roadmap.import.nothingChanged', { reason: step.applyError })}
          />
        )}
        <ImportTzPreview report={step.report} filename={step.filename} />
      </Flex>
    )
    footer = (
      <Flex justify="flex-end" gap={8} wrap>
        <Button type="text" disabled={applying} onClick={close}>
          {t('roadmap.import.cancel')}
        </Button>
        <Button disabled={applying} onClick={chooseAnother}>
          {t('roadmap.import.anotherFile')}
        </Button>
        <Button
          type="primary"
          loading={applying}
          disabled={isNothingNew(step.report)}
          onClick={() => void apply()}
        >
          {t('roadmap.import.apply')}
        </Button>
      </Flex>
    )
  } else if (step.kind === 'invalid' || step.kind === 'checkFailed') {
    if (step.kind === 'invalid') {
      body = <ImportTzProblems problems={step.problems} truncated={step.truncated} />
    } else {
      const copy = hasErrorCopy(step.code) ? errorMessage(step.code, language) : null
      body =
        copy === null ? (
          <Alert
            type="error"
            showIcon
            title={t('roadmap.import.checkFailedTitle')}
            description={t('tz.checkConnection')}
          />
        ) : (
          <Alert type="error" showIcon title={copy} />
        )
    }
    footer = (
      <Flex justify="flex-end" gap={8} wrap>
        <Button type="text" onClick={close}>
          {t('roadmap.import.cancel')}
        </Button>
        <Button onClick={chooseAnother}>{t('roadmap.import.anotherFile')}</Button>
      </Flex>
    )
  } else {
    body = <ImportTzResult report={step.report} />
    footer = (
      <Button type="primary" onClick={close}>
        {t('tz.import.backToTz')}
      </Button>
    )
  }

  return (
    <Modal
      open={open}
      title={t('tz.import.title')}
      width={{ md: 640 }}
      onCancel={close}
      closable={!applying}
      keyboard={!applying}
      mask={{ closable: false }}
      destroyOnHidden
      // The rest (the report on screen) goes once the leave motion ends, so the closing dialog
      // never flashes the picker.
      afterClose={() => setStep(PICK)}
      footer={footer}
    >
      {body}
    </Modal>
  )
}

/**
 * The lead's trigger: default in the ТЗ page header, primary in the empty page (UI-SPEC). It owns
 * no dialog: the page renders one `ImportTzModal` for both buttons, so an applied import, which
 * refetches the overview and so replaces the empty page, never unmounts the open dialog and its
 * result step (ui-features CR-02).
 */
export const ImportTzButton = ({
  primary = false,
  onOpen,
}: {
  primary?: boolean
  onOpen: () => void
}) => {
  const { t } = useLanguageContext()
  return (
    <Button type={primary ? 'primary' : 'default'} icon={<ImportOutlined />} onClick={onOpen}>
      {t('tz.import.title')}
    </Button>
  )
}
