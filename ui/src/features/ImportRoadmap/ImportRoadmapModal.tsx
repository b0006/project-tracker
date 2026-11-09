import { useRef, useState } from 'react'
import { Button, Flex, Modal, Skeleton, Typography, Upload, theme } from 'antd'
import { ImportOutlined, InboxOutlined } from '@ant-design/icons'
import { useImportRoadmapMutation, type ImportReport } from '@/entities/Phase'
import { ImportPreview, ImportResult } from './ImportPreview'
import { isNothingNew } from './importReport'

const { Text, Paragraph } = Typography

// The server's cap (05.2-04, `MAX_DOCUMENT_BYTES`): a bigger file never leaves the browser.
const MAX_FILE_BYTES = 2_097_152

/**
 * The steps (UI-SPEC Contract 7). The parsed document lives only here, in component state: it is
 * never written to storage (T-05.2-32), and Apply sends the very document the preview checked.
 */
type Step =
  | { kind: 'pick' }
  | { kind: 'checking'; filename: string }
  | { kind: 'preview'; filename: string; document: object; report: ImportReport }
  | { kind: 'applying'; filename: string; document: object; report: ImportReport }
  | { kind: 'result'; report: ImportReport }

const PICK: Step = { kind: 'pick' }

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
  const [importRoadmap] = useImportRoadmapMutation()
  const [step, setStep] = useState<Step>(PICK)
  // Each pick, Choose another file and close bumps this, so a late answer for an old pick is
  // dropped instead of replacing what the lead sees now.
  const run = useRef(0)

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
    if (file.size > MAX_FILE_BYTES) return
    let document: object
    try {
      document = JSON.parse(await file.text()) as object
    } catch {
      return
    }
    if (mine !== run.current) return
    setStep({ kind: 'checking', filename })
    try {
      const report = await importRoadmap({
        roadmapImportRequest: { document, apply: false },
      }).unwrap()
      if (mine === run.current) setStep({ kind: 'preview', filename, document, report })
    } catch {
      if (mine === run.current) setStep(PICK)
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
    } catch {
      if (mine === run.current) setStep({ kind: 'preview', filename, document, report })
    }
  }

  let body
  let footer
  if (step.kind === 'pick') {
    body = (
      <Flex vertical gap={16}>
        <Paragraph style={{ margin: 0 }}>
          Load phases, backlog items and tickets from a roadmap file, like
          slack-analog-roadmap.json. Nothing changes until you apply. Phases and tickets that
          already exist are never overwritten.
        </Paragraph>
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
          <p className="ant-upload-text">Choose a roadmap file</p>
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            Click or drop a .json file here, up to 2 MB.
          </Text>
        </Upload.Dragger>
      </Flex>
    )
    footer = <Button onClick={close}>Cancel import</Button>
  } else if (step.kind === 'checking') {
    body = (
      <Flex vertical gap={16}>
        <Text style={{ overflowWrap: 'anywhere' }}>Checking {step.filename}…</Text>
        <Skeleton active title={false} paragraph={{ rows: 4 }} />
      </Flex>
    )
    footer = <Button onClick={close}>Cancel import</Button>
  } else if (step.kind === 'preview' || step.kind === 'applying') {
    body = <ImportPreview report={step.report} filename={step.filename} />
    footer = (
      <Flex justify="flex-end" gap={8} wrap>
        <Button type="text" disabled={applying} onClick={close}>
          Cancel import
        </Button>
        <Button disabled={applying} onClick={chooseAnother}>
          Choose another file
        </Button>
        <Button
          type="primary"
          loading={applying}
          disabled={isNothingNew(step.report)}
          onClick={() => void apply()}
        >
          Apply import
        </Button>
      </Flex>
    )
  } else {
    body = <ImportResult report={step.report} onNavigate={close} />
    footer = (
      <Button type="primary" onClick={close}>
        Back to roadmap
      </Button>
    )
  }

  return (
    <Modal
      open={open}
      title="Import roadmap"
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

/** The lead's trigger: default in the overview header, primary in the empty roadmap (UI-SPEC). */
export const ImportRoadmapButton = ({ primary = false }: { primary?: boolean }) => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        type={primary ? 'primary' : 'default'}
        icon={<ImportOutlined />}
        onClick={() => setOpen(true)}
      >
        Import roadmap
      </Button>
      <ImportRoadmapModal open={open} onClose={() => setOpen(false)} />
    </>
  )
}
