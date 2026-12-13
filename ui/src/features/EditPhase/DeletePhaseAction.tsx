import { App, Button, Dropdown, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import { DeleteOutlined, EllipsisOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useDeletePhaseMutation, type PhaseDetail } from '@/entities/Phase'
import { errorMessage, getErrorCode, getErrorExtra } from '@/shared/api'
import { getRouteRoadmap } from '@/shared/const/router'
import { counted, type CountForms } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

const TICKET_FORMS: CountForms = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }

interface Props {
  phase: PhaseDetail
}

/** `extra.count` when it is a whole number the UI can say; undefined for anything else. */
const countOf = (error: unknown): number | undefined => {
  const { count } = getErrorExtra(error)
  return typeof count === 'number' && Number.isInteger(count) && count >= 0 ? count : undefined
}

/**
 * The lead's More menu on the detail page (D-08, UI-SPEC Contract 6, U21) with **Delete phase**.
 * Only an empty phase can be deleted: the item is disabled with the reason whenever the phase has
 * any ticket, WONTFIX included (`tickets` lists them all; `progress.total` leaves WONTFIX out, so
 * it is not the test). The server still decides: a ticket added meanwhile answers
 * `phase_has_tickets`, which names the count it saw, and the phase refetches through its cache tag.
 */
export const DeletePhaseAction = ({ phase }: Props) => {
  const { message, modal } = App.useApp()
  const navigate = useNavigate()
  const { language, t } = useLanguageContext()
  const [deletePhase] = useDeletePhaseMutation()
  const { num } = phase
  const ticketCount = phase.tickets.length
  const blocked = ticketCount > 0

  const remove = async () => {
    try {
      await deletePhase({ num }).unwrap()
      message.success(t('phase.deletedToast', { num }))
      navigate(getRouteRoadmap(), { replace: true })
    } catch (error) {
      const code = getErrorCode(error)
      const count = code === 'phase_has_tickets' ? countOf(error) : undefined
      // The count is a checked number rendered as text; the static line itself never changes.
      message.error(
        count !== undefined
          ? t('phase.deleteHasTickets', { count: counted(count, language, TICKET_FORMS) })
          : errorMessage(code, language),
      )
    }
  }

  const confirmDelete = () => {
    modal.confirm({
      title: t('phase.deleteTitle', { num }),
      content: t('phase.deleteContent'),
      okText: t('phase.deleteOk'),
      okButtonProps: { danger: true },
      cancelText: t('phase.deleteCancel'),
      onOk: remove,
    })
  }

  const items: MenuProps['items'] = [
    {
      key: 'delete',
      danger: true,
      icon: <DeleteOutlined />,
      disabled: blocked,
      label: blocked ? (
        <Tooltip
          title={t('phase.deleteBlockedTip', {
            count: counted(ticketCount, language, TICKET_FORMS),
          })}
        >
          <span>{t('phase.deleteOk')}</span>
        </Tooltip>
      ) : (
        t('phase.deleteOk')
      ),
    },
  ]

  const onClick: MenuProps['onClick'] = ({ key }) => {
    if (key === 'delete' && !blocked) confirmDelete()
  }

  return (
    <Dropdown trigger={['click']} menu={{ items, onClick }}>
      <Button icon={<EllipsisOutlined />} aria-label={t('phase.moreAria', { num })} />
    </Dropdown>
  )
}
