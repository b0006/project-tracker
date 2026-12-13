import { App, Button, Dropdown } from 'antd'
import { EllipsisOutlined, InboxOutlined, UndoOutlined } from '@ant-design/icons'
import {
  useArchiveDocPageMutation,
  useUnarchiveDocPageMutation,
  type DocPage,
} from '@/entities/Doc'
import { errorMessage, getErrorCode } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'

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
  const { language, t } = useLanguageContext()
  const [archivePage] = useArchiveDocPageMutation()

  const archive = async () => {
    try {
      await archivePage({ pageId: page.id }).unwrap()
      message.success(t('docs.archivedToast', { title: page.title }))
    } catch (error: unknown) {
      message.error(errorMessage(getErrorCode(error), language))
    }
  }

  const confirmArchive = () => {
    modal.confirm({
      title: t('docs.archiveConfirmTitle', { title: page.title }),
      content: t('docs.archiveConfirmBody'),
      okText: t('docs.archivePage'),
      cancelText: t('docs.keepPage'),
      onOk: archive,
    })
  }

  return (
    <Dropdown
      trigger={['click']}
      menu={{
        items: [
          { key: 'archive', icon: <InboxOutlined aria-hidden />, label: t('docs.archivePage') },
        ],
        onClick: ({ key }) => {
          if (key === 'archive') confirmArchive()
        },
      }}
    >
      <Button
        size="small"
        icon={<EllipsisOutlined aria-hidden />}
        aria-label={t('docs.moreActions', { title: page.title })}
      />
    </Dropdown>
  )
}

/** The archived banner's **Unarchive page** (lead, team pages): no confirm, it only undoes. */
export const UnarchiveButton = ({ page }: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
  const [unarchivePage, { isLoading }] = useUnarchiveDocPageMutation()

  const unarchive = async () => {
    try {
      await unarchivePage({ pageId: page.id }).unwrap()
      message.success(t('docs.unarchivedToast', { title: page.title }))
    } catch (error: unknown) {
      message.error(errorMessage(getErrorCode(error), language))
    }
  }

  return (
    <Button
      size="small"
      icon={<UndoOutlined aria-hidden />}
      loading={isLoading}
      onClick={() => void unarchive()}
    >
      {t('docs.unarchive')}
    </Button>
  )
}
