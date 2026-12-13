import { useRef, useState } from 'react'
import { Alert, Button, Flex, Modal, Skeleton, Typography, Upload, theme } from 'antd'
import { ImportOutlined, InboxOutlined } from '@ant-design/icons'
import { useImportRoadmapMutation, type ImportReport } from '@/entities/Phase'
import { errorMessage, getErrorCode, getErrorExtra, hasErrorCopy } from '@/shared/api'
import type { TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { ImportPreview, ImportProblems, ImportResult } from './ImportPreview'
import {
  isJsonObject,
  isNothingNew,
  problemList,
  problemsTruncated,
  type ImportProblem,
} from './importReport'

const { Text, Paragraph } = Typography

// The server's cap (05.2-04, `MAX_DOCUMENT_BYTES`): a bigger file never leaves the browser.
const MAX_FILE_BYTES = 2_097_152

/**
 * The steps (UI-SPEC Contract 7). The parsed document lives only here, in component state: it is
 * never written to storage (T-05.2-32), and Apply sends the very document the preview checked.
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
      document: object
      report: ImportReport
      applyError?: string
    }
  | { kind: 'applying'; filename: string; document: object; report: ImportReport }
  | { kind: 'result'; report: ImportReport }
  // `invalid_roadmap_file` on the preview or the apply, with the server's problems.
  | { kind: 'invalid'; problems: ImportProblem[]; truncated: boolean }
  // The preview failed for another reason; `code` picks the line.
  | { kind: 'checkFailed'; code: string | undefined }

type FileProblem = 'too_large' | 'invalid_json'

/** Why the last file was refused, per problem (the 2 MB cap and the JSON parse). */
const FILE_PROBLEM_KEYS: Record<FileProblem, TranslationKey> = {
  too_large: 'roadmap.import.tooLarge',
  invalid_json: 'roadmap.import.invalidJson',
}

const PICK: Step = { kind: 'pick' }

/** The `invalid_roadmap_file` step from the error body's `errors` (untrusted). */
const invalidStep = (error: unknown): Step => {
  const { errors } = getErrorExtra(error)
  return { kind: 'invalid', problems: problemList(errors), truncated: problemsTruncated(errors) }
}

export interface ImportRoadmapModalProps {
  open: boolean
  onClose: () => void
}

/**
 * The lead's Import roadmap dialog (D-15..D-17): pick a file → automatic preview → Apply import →
 * the created ticket range. Nothing is written before Apply, so closing at any step but applying
 * discards everything. No URL import and no paste box (D-15).
 */
export const ImportRoadmapModal = ({ open, onClose }: ImportRoadmapModalProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const [importRoadmap] = useImportRoadmapMutation()
  const [step, setStep] = useState<Step>(PICK)
  // Each pick, Choose another file and close bumps this, so a late answer for an old pick is
  // dropped instead of replacing what the lead sees now.
  const run = useRef(0)

  /**
   * Why an Apply failed, after "Nothing was changed.": the code's line when it has one (a lead
   * demoted since the preview, 413), else the connection hint, since a retry may then work.
   */
  const applyErrorLine = (code: string | undefined): string => {
    if (code === 'payload_too_large') return t('roadmap.import.tooLarge')
    return hasErrorCopy(code) ? errorMessage(code, language) : t('roadmap.checkConnection')
  }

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
    onClose()
  }

  const chooseAnother = () => {
    run.current += 1
    setStep(PICK)
  }

  const preview = async (file: File) => {
    const mine = ++run.current
    const filename = file.name
    // Checked before the file is read, so a huge file never reaches memory (T-05.2-31).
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
      const report = await importRoadmap({
        roadmapImportRequest: { document, apply: false },
      }).unwrap()
      if (mine === run.current) setStep({ kind: 'preview', filename, document, report })
    } catch (e) {
      if (mine !== run.current) return
      const code = getErrorCode(e)
      if (code === 'invalid_roadmap_file') {
        setStep(invalidStep(e))
      } else if (code === 'payload_too_large') {
        setStep({ kind: 'pick', problem: 'too_large' })
      } else {
        setStep({ kind: 'checkFailed', code })
      }
    }
  }

  const apply = async () => {
    if (step.kind !== 'preview') return
    const { filename, document, report } = step
    const mine = run.current
    setStep({ kind: 'applying', filename, document, report })
    try {
      const result = await importRoadmap({
        roadmapImportRequest: { document, apply: true },
      }).unwrap()
      if (mine === run.current) setStep({ kind: 'result', report: result })
    } catch (e) {
      if (mine !== run.current) return
      // The import is one transaction: a failed apply wrote nothing (05.2-04).
      const code = getErrorCode(e)
      if (code === 'invalid_roadmap_file') {
        setStep(invalidStep(e))
      } else {
        setStep({ kind: 'preview', filename, document, report, applyError: applyErrorLine(code) })
      }
    }
  }

  let body
  let footer
  if (step.kind === 'pick') {
    body = (
      <Flex vertical gap={16}>
        {step.problem && <Alert type="error" showIcon title={t(FILE_PROBLEM_KEYS[step.problem])} />}
        <Paragraph style={{ margin: 0 }}>{t('roadmap.import.intro')}</Paragraph>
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
        <Text style={{ overflowWrap: 'anywhere' }}>{t('roadmap.import.checking', { filename: step.filename })}</Text>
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
        <ImportPreview report={step.report} filename={step.filename} />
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
      body = <ImportProblems problems={step.problems} truncated={step.truncated} />
    } else {
      const copy = hasErrorCopy(step.code) ? errorMessage(step.code, language) : null
      body =
        copy === null ? (
          <Alert
            type="error"
            showIcon
            title={t('roadmap.import.checkFailedTitle')}
            description={t('roadmap.checkConnection')}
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
    body = <ImportResult report={step.report} onNavigate={close} />
    footer = (
      <Button type="primary" onClick={close}>
        {t('roadmap.import.backToRoadmap')}
      </Button>
    )
  }

  return (
    <Modal
      open={open}
      title={t('roadmap.import.title')}
      width={{ md: 640 }}
      onCancel={close}
      closable={!applying}
      keyboard={!applying}
      mask={{ closable: false }}
      destroyOnHidden
      footer={footer}
    >
      {body}
    </Modal>
  )
}

export interface ImportRoadmapButtonProps {
  primary?: boolean
  /**
   * When given, the button only calls it and renders no Modal: the caller owns one
   * `ImportRoadmapModal`, so the dialog outlives a trigger that unmounts (the empty roadmap's
   * button goes away once the first import fills it). Without it, the button keeps its own Modal.
   */
  onOpen?: () => void
}

/** The lead's trigger: default in the overview header, primary in the empty roadmap (UI-SPEC). */
export const ImportRoadmapButton = ({ primary = false, onOpen }: ImportRoadmapButtonProps) => {
  const [open, setOpen] = useState(false)
  const { t } = useLanguageContext()
  const button = (
    <Button
      type={primary ? 'primary' : 'default'}
      icon={<ImportOutlined />}
      onClick={() => (onOpen ? onOpen() : setOpen(true))}
    >
      {t('roadmap.import.title')}
    </Button>
  )
  if (onOpen) return button
  return (
    <>
      {button}
      <ImportRoadmapModal open={open} onClose={() => setOpen(false)} />
    </>
  )
}
