import { Alert, App, Button, Flex } from 'antd'
import { ArrowRightOutlined, RollbackOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  refreshDocPage,
  useSaveDocPageMutation,
  type DocPage,
  type DocVersion,
} from '@/entities/Doc'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteDoc } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useAppDispatch } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  /** The current page (its revision is the one a Restore sends). */
  page: DocPage
  /** The old version on screen. */
  version: DocVersion
}

/**
 * The old-version banner (UI-SPEC "Viewing an old version", U24, U25): who saved it and when,
 * **Back to the current version** and, on team pages, **Restore this version**. Restore is a
 * normal save (D-05, T-05-39): the version's title, body, status, superseded-by, labels and
 * visibility with the note `Restored version {n}` and the page's current revision, so it appends
 * a new version and never rewrites history. A teammate's save in between (`stale_doc`) keeps the
 * banner and refetches the page and its history.
 */
export const VersionBanner = ({ page, version }: Props) => {
  const { message, modal } = App.useApp()
  const { language, t } = useLanguageContext()
  const navigate = useNavigate()
  const dispatch = useAppDispatch()
  const [savePage] = useSaveDocPageMutation()
  const n = version.version
  const when = formatTimestamp(version.created_at, undefined, undefined, language)
  // An authorless version is a repo sync, or the generator's on a generated page (D-10).
  const savedBy = version.author
    ? t('docs.savedByOn', { name: version.author.name, time: when })
    : page.source === 'generated'
      ? t('docs.generatedOn', { time: when })
      : t('docs.syncedOn', { time: when })
  // Restoring the current version would change nothing (no View on the Current row, but the URL
  // can still name it).
  const canRestore = page.source === 'team' && n !== page.version

  const restore = async () => {
    try {
      const result = await savePage({
        pageId: page.id,
        docSaveRequest: {
          title: version.title,
          body_md: version.body_md,
          // As stored in that version: `null` keeps a plain page's (empty) status, `""` clears
          // superseded-by (05-07 save semantics).
          status: version.status,
          superseded_by: version.superseded_by?.path ?? '',
          spec_labels: version.spec_labels,
          visibility: version.visibility,
          // The stored change note is version data, not UI copy: it stays the fixed English line
          // that the docs' history convention names.
          change_note: `Restored version ${n}`,
          revision: page.revision,
        },
      }).unwrap()
      navigate(getRouteDoc(page.path))
      if (result.changed) {
        message.success(t('docs.restoredToast', { version: n, next: result.page.version }))
      } else {
        message.info(t('docs.editorNoChanges'))
      }
    } catch (error: unknown) {
      const code = getErrorCode(error)
      if (code === 'stale_doc') {
        message.warning(errorMessage('stale_doc', language))
        dispatch(refreshDocPage(page))
      } else {
        message.error(errorMessage(code, language))
      }
    }
  }

  const confirmRestore = () => {
    modal.confirm({
      title: t('docs.restoreConfirmTitle', { version: n }),
      content: t('docs.restoreConfirmBody', { next: page.version + 1 }),
      okText: t('docs.restoreButton'),
      cancelText: t('docs.keepCurrent'),
      onOk: restore,
    })
  }

  return (
    <Alert
      type="info"
      showIcon
      data-testid="doc-version-banner"
      title={t('docs.viewingVersion', { version: n, total: version.current_version })}
      description={
        <Flex vertical gap={8} align="flex-start">
          <span>{savedBy}</span>
          <Flex gap={8} wrap>
            <Button
              size="small"
              icon={<ArrowRightOutlined aria-hidden />}
              onClick={() => navigate(getRouteDoc(page.path))}
            >
              {t('docs.backToCurrent')}
            </Button>
            {canRestore && (
              <Button size="small" icon={<RollbackOutlined aria-hidden />} onClick={confirmRestore}>
                {t('docs.restoreThis')}
              </Button>
            )}
          </Flex>
        </Flex>
      }
    />
  )
}
