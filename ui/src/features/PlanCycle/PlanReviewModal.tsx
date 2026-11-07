import { useRef, useState } from 'react'
import { App, Button, Flex, Modal, Typography } from 'antd'
import {
  planSkipReasonCopy,
  usePlanCycleMutation,
  type PlanItem,
  type PlanResult,
} from '@/entities/Cycle'
import { TicketKey } from '@/entities/Ticket'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Text } = Typography

/**
 * A preview together with the exact request that produced it. Apply sends this request again with
 * `apply: true`, never the live picks or the page's current week (WR-UI-01).
 */
export interface PlanPreview {
  cycleKey: string
  add: string[]
  remove: string[]
  result: PlanResult
}

interface Props {
  open: boolean
  /** null once the preview is dropped; the modal then closes and Apply does nothing. */
  preview: PlanPreview | null
  onClose: () => void
  onApplied: () => void
}

const appliedText = (r: PlanResult) => {
  const parts = []
  if (r.added) parts.push(`${r.added} added`)
  if (r.removed) parts.push(`${r.removed} removed`)
  return parts.length ? `Plan applied: ${parts.join(', ')}.` : 'Plan applied.'
}

const lateSkipText = (n: number) =>
  n === 1
    ? '1 change was skipped because the ticket changed in the meantime.'
    : `${n} changes were skipped because those tickets changed in the meantime.`

const Row = ({ item, withReason }: { item: PlanItem; withReason?: boolean }) => (
  <Flex gap={8} align="baseline" wrap>
    <TicketKey id={item.ticket_id ?? 0} ticketKey={item.key} />
    {item.title && <Text>{item.title}</Text>}
    {withReason && <Text type="secondary">{planSkipReasonCopy(item.reason)}</Text>}
  </Flex>
)

const Section = ({
  label,
  items,
  withReason,
}: {
  label: string
  items: PlanItem[]
  withReason?: boolean
}) => (
  <Flex vertical gap={4}>
    <Text strong>
      {label} ({items.length})
    </Text>
    {items.map((i) => (
      <Row key={`${i.action}-${i.key}`} item={i} withReason={withReason} />
    ))}
  </Flex>
)

/**
 * The review step (D-19, UI-SPEC "Review step"): the server's preview, shown as what will be
 * added, removed and skipped. Apply sends the very same request with `apply: true`, so what the
 * lead reviewed is what runs. Closing it (Esc, mask, Back to editing) keeps every pick in the URL.
 */
export const PlanReviewModal = ({ open, preview, onClose, onApplied }: Props) => {
  const { message } = App.useApp()
  const [planCycle] = usePlanCycleMutation()
  // The ref stops a double click before the loading state renders (as TakeButton and
  // CloseCycleButton do), and a preview that was applied can't be applied again while the modal
  // animates out (WR-UI-05).
  const inFlight = useRef(false)
  const appliedPreview = useRef<PlanPreview | null>(null)
  const [applying, setApplying] = useState(false)
  // The last preview stays on screen while the modal animates out after it was dropped.
  const [shown, setShown] = useState(preview)
  if (preview && preview !== shown) setShown(preview)

  const items = shown?.result.items ?? []
  const willAdd = items.filter((i) => i.action === 'add')
  const willRemove = items.filter((i) => i.action === 'remove')
  const skipped = items.filter((i) => i.action === 'skip')
  const actionable = willAdd.length + willRemove.length > 0

  const apply = async () => {
    if (!preview || inFlight.current || appliedPreview.current === preview) return
    inFlight.current = true
    setApplying(true)
    try {
      const result = await planCycle({
        cycle: preview.cycleKey,
        planRequest: { add: preview.add, remove: preview.remove, apply: true },
      }).unwrap()
      message.success(appliedText(result))
      const late = result.skipped - preview.result.skipped
      if (late > 0) message.warning(lateSkipText(late))
      appliedPreview.current = preview
      onApplied()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
      setApplying(false)
    }
  }

  return (
    <Modal
      open={open}
      title={shown ? `Review plan for ${shown.cycleKey}` : null}
      onCancel={onClose}
      destroyOnHidden
      footer={
        <Flex justify="flex-end" gap={8}>
          <Button onClick={onClose}>Back to editing</Button>
          <Button
            type="primary"
            disabled={!actionable || !preview}
            loading={applying}
            onClick={() => void apply()}
          >
            Apply plan
          </Button>
        </Flex>
      }
    >
      <Flex vertical gap={16}>
        {!actionable && <Text type="secondary">Nothing to apply. Every change was skipped.</Text>}
        {actionable && <Section label="Will add" items={willAdd} />}
        {actionable && <Section label="Will remove" items={willRemove} />}
        {skipped.length > 0 && <Section label="Skipped" items={skipped} withReason />}
      </Flex>
    </Modal>
  )
}
