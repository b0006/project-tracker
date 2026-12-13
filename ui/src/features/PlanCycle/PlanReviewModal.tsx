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
import type { Language } from '@/shared/const/languages'
import { counted, translate, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

type Translator = (key: TranslationKey, params?: Record<string, string | number>) => string

// Tickets counted in the apply toast (`2 added` / `добавлено 2 тикета`).
const TICKET_FORMS = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }
const CHANGE_FORMS = {
  one: 'change',
  ruOne: 'изменение',
  ruFew: 'изменения',
  ruMany: 'изменений',
}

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

const appliedText = (r: PlanResult, language: Language, t: Translator) => {
  const parts: string[] = []
  // English names only the count (`2 added`); Russian uses the counted noun in its template.
  if (r.added) {
    parts.push(t('cycles.plan.addedN', { n: r.added, tickets: counted(r.added, language, TICKET_FORMS) }))
  }
  if (r.removed) {
    parts.push(
      t('cycles.plan.removedN', { n: r.removed, tickets: counted(r.removed, language, TICKET_FORMS) }),
    )
  }
  return parts.length ? t('cycles.plan.applied', { parts: parts.join(', ') }) : t('cycles.plan.appliedPlain')
}

const lateSkipText = (n: number, language: Language, t: Translator) =>
  t(n === 1 ? 'cycles.plan.lateSkipOne' : 'cycles.plan.lateSkipMany', {
    n: counted(n, language, CHANGE_FORMS),
  })

const Row = ({
  item,
  withReason,
  language,
}: {
  item: PlanItem
  withReason?: boolean
  language: Language
}) => (
  <Flex gap={8} align="baseline" wrap>
    <TicketKey id={item.ticket_id ?? 0} ticketKey={item.key} />
    {item.title && <Text>{item.title}</Text>}
    {withReason && (
      <Text type="secondary">{planSkipReasonCopy(item.reason, language)}</Text>
    )}
  </Flex>
)

const Section = ({
  label,
  items,
  withReason,
  language,
}: {
  label: string
  items: PlanItem[]
  withReason?: boolean
  language: Language
}) => (
  <Flex vertical gap={4}>
    <Text strong>
      {label} ({items.length})
    </Text>
    {items.map((i) => (
      <Row key={`${i.action}-${i.key}`} item={i} withReason={withReason} language={language} />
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
  const { language, t } = useLanguageContext()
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
      message.success(appliedText(result, language, t))
      const late = result.skipped - preview.result.skipped
      if (late > 0) message.warning(lateSkipText(late, language, t))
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
      title={shown ? t('cycles.plan.reviewTitle', { key: shown.cycleKey }) : null}
      onCancel={onClose}
      destroyOnHidden
      footer={
        <Flex justify="flex-end" gap={8}>
          <Button onClick={onClose}>{t('cycles.plan.back')}</Button>
          <Button
            type="primary"
            disabled={!actionable || !preview}
            loading={applying}
            onClick={() => void apply()}
          >
            {t('cycles.plan.apply')}
          </Button>
        </Flex>
      }
    >
      <Flex vertical gap={16}>
        {!actionable && <Text type="secondary">{t('cycles.plan.nothingToApply')}</Text>}
        {actionable && <Section label={t('cycles.willAdd')} items={willAdd} language={language} />}
        {actionable && (
          <Section label={t('cycles.willRemove')} items={willRemove} language={language} />
        )}
        {skipped.length > 0 && (
          <Section label={t('cycles.plan.skippedSection')} items={skipped} withReason language={language} />
        )}
      </Flex>
    </Modal>
  )
}
