import { App, Button, Dropdown, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import { DeleteOutlined, EllipsisOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useDeletePhaseMutation, type PhaseDetail } from '@/entities/Phase'
import { errorMessage, getErrorCode, getErrorExtra } from '@/shared/api'
import { getRouteRoadmap } from '@/shared/const/router'
import { plural } from '@/shared/lib/plural'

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
  const [deletePhase] = useDeletePhaseMutation()
  const { num } = phase
  const ticketCount = phase.tickets.length
  const blocked = ticketCount > 0

  const remove = async () => {
    try {
      await deletePhase({ num }).unwrap()
      message.success(`Deleted phase ${num}.`)
      navigate(getRouteRoadmap(), { replace: true })
    } catch (error) {
      const code = getErrorCode(error)
      const count = code === 'phase_has_tickets' ? countOf(error) : undefined
      // The count is a checked number rendered as text; the static line itself never changes.
      message.error(
        count !== undefined
          ? `This phase has ${plural(count, 'ticket')} now. Move them or set their Phase to None, then delete it.`
          : errorMessage(code),
      )
    }
  }

  const confirmDelete = () => {
    modal.confirm({
      title: `Delete phase ${num}?`,
      content:
        "It leaves the roadmap, and phases that depended on it stop waiting for it. This can't be undone.",
      okText: 'Delete phase',
      okButtonProps: { danger: true },
      cancelText: 'Keep phase',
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
          title={`Move its ${plural(ticketCount, 'ticket')} to another phase or set their Phase to None first. Only an empty phase can be deleted.`}
        >
          <span>Delete phase</span>
        </Tooltip>
      ) : (
        'Delete phase'
      ),
    },
  ]

  const onClick: MenuProps['onClick'] = ({ key }) => {
    if (key === 'delete' && !blocked) confirmDelete()
  }

  return (
    <Dropdown trigger={['click']} menu={{ items, onClick }}>
      <Button icon={<EllipsisOutlined />} aria-label={`More actions for phase ${num}`} />
    </Dropdown>
  )
}
