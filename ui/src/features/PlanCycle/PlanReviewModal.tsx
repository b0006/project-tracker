import { App, Button, Flex, Modal, Typography } from 'antd'
import {
  planSkipReasonCopy,
  usePlanCycleMutation,
  type Cycle,
  type PlanItem,
  type PlanResult,
} from '@/entities/Cycle'
import { TicketKey } from '@/entities/Ticket'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Text } = Typography

interface Props {
  open: boolean
  cycle: Pick<Cycle, 'key'>
  /** The `apply: false` result for exactly `add` / `remove`. */
  preview: PlanResult | null
  add: string[]
  remove: string[]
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
 * added, removed and skipped. Apply sends the very same refs with `apply: true`, so what the lead
 * reviewed is what runs. Closing it (Esc, mask, Back to editing) keeps every pick in the URL.
 */
export const PlanReviewModal = ({ open, cycle, preview, add, remove, onClose, onApplied }: Props) => {
  const { message } = App.useApp()
  const [planCycle, { isLoading: applying }] = usePlanCycleMutation()

  const items = preview?.items ?? []
  const willAdd = items.filter((i) => i.action === 'add')
  const willRemove = items.filter((i) => i.action === 'remove')
  const skipped = items.filter((i) => i.action === 'skip')
  const actionable = willAdd.length + willRemove.length > 0

  const apply = async () => {
    try {
      const result = await planCycle({
        cycle: cycle.key,
        planRequest: { add, remove, apply: true },
      }).unwrap()
      message.success(appliedText(result))
      const late = result.skipped - (preview?.skipped ?? 0)
      if (late > 0) message.warning(lateSkipText(late))
      onApplied()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  return (
    <Modal
      open={open}
      title={`Review plan for ${cycle.key}`}
      onCancel={onClose}
      destroyOnHidden
      footer={
        <Flex justify="flex-end" gap={8}>
          <Button onClick={onClose}>Back to editing</Button>
          <Button
            type="primary"
            disabled={!actionable}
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
