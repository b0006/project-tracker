import { App, Button, Dropdown } from 'antd'
import { EllipsisOutlined, InboxOutlined, UndoOutlined } from '@ant-design/icons'
import {
  useArchiveDocPageMutation,
  useUnarchiveDocPageMutation,
  type DocPage,
} from '@/entities/Doc'
import { errorMessage, getErrorCode } from '@/shared/api'

interface Props {
  page: DocPage
}

/**
 * **More** → **Archive page** (D-05, UI-SPEC "Archived page", U11, U26): archiving is soft and
 * reversible, so the confirm is not destructive; it is kept one step away from Edit. The page
 * stays where it is with the archived banner. There is no delete anywhere (T-05-42).
 */
export const ArchiveMenu = ({ page }: Props) => {
  const { message, modal } = App.useApp()
  const [archivePage] = useArchiveDocPageMutation()

  const archive = async () => {
    try {
      await archivePage({ pageId: page.id }).unwrap()
      message.success(`Archived ${page.title}.`)
    } catch (error: unknown) {
      message.error(errorMessage(getErrorCode(error)))
    }
  }

  const confirmArchive = () => {
    modal.confirm({
      title: `Archive ${page.title}?`,
      content:
        'It leaves the tree and search. Links to it keep working, and you can unarchive it from the page.',
      okText: 'Archive page',
      cancelText: 'Keep page',
      onOk: archive,
    })
  }

  return (
    <Dropdown
      trigger={['click']}
      menu={{
        items: [{ key: 'archive', icon: <InboxOutlined aria-hidden />, label: 'Archive page' }],
        onClick: ({ key }) => {
          if (key === 'archive') confirmArchive()
        },
      }}
    >
      <Button
        size="small"
        icon={<EllipsisOutlined aria-hidden />}
        aria-label={`More actions for ${page.title}`}
      />
    </Dropdown>
  )
}

/** The archived banner's **Unarchive page** (lead, team pages): no confirm, it only undoes. */
export const UnarchiveButton = ({ page }: Props) => {
  const { message } = App.useApp()
  const [unarchivePage, { isLoading }] = useUnarchiveDocPageMutation()

  const unarchive = async () => {
    try {
      await unarchivePage({ pageId: page.id }).unwrap()
      message.success(`${page.title} is back in the tree and search.`)
    } catch (error: unknown) {
      message.error(errorMessage(getErrorCode(error)))
    }
  }

  return (
    <Button
      size="small"
      icon={<UndoOutlined aria-hidden />}
      loading={isLoading}
      onClick={() => void unarchive()}
    >
      Unarchive page
    </Button>
  )
}
