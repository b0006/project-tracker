import { useRef, useState } from 'react'
import { Button, Flex, Modal, Typography } from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { useSubmitReportMutation, type ReportSections, type SubmitResult } from '@/entities/Report'
import { useLanguageContext } from '@/shared/lib/language'
import { ChannelText } from '@/shared/ui/ChannelText'

const { Text } = Typography

/** Exactly what the preview was built from; the confirm sends this. The editor keeps its
 * textareas read-only for the whole flow, so it is also what the textareas show. */
export interface SubmitRequest {
  sections: ReportSections
  revision: number
}

interface Props {
  reportId: number
  cycleKey: string
  /** A version was submitted before: the button reads Submit again and the copy says "updated". */
  again: boolean
  /** Full-width button (the phone action row). */
  block?: boolean
  /** Saves pending edits first; resolves false when the submit must not go (a conflict). */
  prepare: () => Promise<boolean>
  /** The sections and revision to submit, read after `prepare`. */
  getRequest: () => SubmitRequest
  /** Called when a preview starts, so the editor can clear the previous validation errors and
   * freeze its textareas. */
  onStart?: () => void
  /** Called once the flow is over, however it ended (no preview, an error, Back to editing,
   * a submit), after `onSubmitted` / `onError`. */
  onEnd?: () => void
  onSubmitted: (result: SubmitResult, request: SubmitRequest) => void
  /** Any preview or confirm error. The modal closes; the editor shows it (UI-SPEC U7). */
  onError: (error: unknown) => void
}

interface Preview {
  request: SubmitRequest
  result: SubmitResult
}

/**
 * Submit report (D-10, UI-SPEC "Submit"): flush the autosave, ask the server for the rendered
 * block (`confirm: false`, nothing is written), show it, and send the same request with
 * `confirm: true` only from the modal's Submit report. What the member reviewed is what the lead
 * copies into «Еженедельные отчёты». Esc, the mask and Back to editing close it without loss.
 */
export const SubmitReportModal = ({
  reportId,
  cycleKey,
  again,
  block,
  prepare,
  getRequest,
  onStart,
  onEnd,
  onSubmitted,
  onError,
}: Props) => {
  const { t } = useLanguageContext()
  const [submitReport] = useSubmitReportMutation()
  // The ref stops a double click before the loading state renders (as TakeButton does).
  const inFlight = useRef(false)
  const [previewing, setPreviewing] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [open, setOpen] = useState(false)
  // Kept after closing so the title and text stay while the modal animates out.
  const [preview, setPreview] = useState<Preview | null>(null)

  const start = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setPreviewing(true)
    onStart?.()
    let opened = false
    try {
      if (!(await prepare())) return
      const request = getRequest()
      const result = await submitReport({
        reportId,
        reportSubmitRequest: { ...request.sections, revision: request.revision, confirm: false },
      }).unwrap()
      setPreview({ request, result })
      setOpen(true)
      opened = true
    } catch (e: unknown) {
      onError(e)
    } finally {
      if (!opened) onEnd?.()
      inFlight.current = false
      setPreviewing(false)
    }
  }

  // Returned to the modal's onOk, so its Submit report stays loading until the submit lands.
  const confirm = async () => {
    if (!preview || inFlight.current) return
    inFlight.current = true
    setConfirming(true)
    try {
      const { request } = preview
      const result = await submitReport({
        reportId,
        reportSubmitRequest: { ...request.sections, revision: request.revision, confirm: true },
      }).unwrap()
      setOpen(false)
      onSubmitted(result, request)
    } catch (e: unknown) {
      setOpen(false)
      onError(e)
    } finally {
      inFlight.current = false
      setConfirming(false)
      onEnd?.()
    }
  }

  return (
    <>
      <Button
        type="primary"
        block={block}
        icon={<SendOutlined />}
        loading={previewing}
        onClick={() => void start()}
      >
        {again ? t('report.submitAgain') : t('report.submit')}
      </Button>
      <Modal
        open={open}
        width={720}
        title={
          again
            ? t('report.submitUpdatedTitle', { cycleKey })
            : t('report.submitTitle', { cycleKey })
        }
        okText={t('report.submit')}
        cancelText={t('report.backToEditing')}
        confirmLoading={confirming}
        onOk={confirm}
        onCancel={() => {
          // Esc or the mask while the confirm is on the wire: the confirm's own end applies.
          setOpen(false)
          if (!inFlight.current) onEnd?.()
        }}
      >
        <Flex vertical gap={16}>
          <Text type="secondary">
            {t('report.submitPreviewNote')}
          </Text>
          {preview && <ChannelText text={preview.result.rendered_text} maxHeight="60vh" />}
          {again && <Text>{t('report.submitAgainNote')}</Text>}
        </Flex>
      </Modal>
    </>
  )
}
