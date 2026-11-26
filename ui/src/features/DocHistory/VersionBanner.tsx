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
  const navigate = useNavigate()
  const dispatch = useAppDispatch()
  const [savePage] = useSaveDocPageMutation()
  const n = version.version
  const when = formatTimestamp(version.created_at)
  // An authorless version is a repo sync, or the generator's on a generated page (D-10).
  const savedBy = version.author
    ? `Saved by ${version.author.name} on ${when}.`
    : page.source === 'generated'
      ? `Generated from the schema on ${when}.`
      : `Synced from the repo on ${when}.`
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
          change_note: `Restored version ${n}`,
          revision: page.revision,
        },
      }).unwrap()
      navigate(getRouteDoc(page.path))
      if (result.changed) {
        message.success(`Restored version ${n} as version ${result.page.version}.`)
      } else {
        message.info('No changes to save.')
      }
    } catch (error: unknown) {
      const code = getErrorCode(error)
      if (code === 'stale_doc') {
        message.warning(errorMessage('stale_doc'))
        dispatch(refreshDocPage(page))
      } else {
        message.error(errorMessage(code))
      }
    }
  }

  const confirmRestore = () => {
    modal.confirm({
      title: `Restore version ${n}?`,
      content: `Its content is saved as a new version ${page.version + 1}. Nothing in the history is lost.`,
      okText: 'Restore version',
      cancelText: 'Keep current version',
      onOk: restore,
    })
  }

  return (
    <Alert
      type="info"
      showIcon
      data-testid="doc-version-banner"
      title={`You're viewing version ${n} of ${version.current_version}.`}
      description={
        <Flex vertical gap={8} align="flex-start">
          <span>{savedBy}</span>
          <Flex gap={8} wrap>
            <Button
              size="small"
              icon={<ArrowRightOutlined aria-hidden />}
              onClick={() => navigate(getRouteDoc(page.path))}
            >
              Back to the current version
            </Button>
            {canRestore && (
              <Button size="small" icon={<RollbackOutlined aria-hidden />} onClick={confirmRestore}>
                Restore this version
              </Button>
            )}
          </Flex>
        </Flex>
      }
    />
  )
}
