import type { CSSProperties } from 'react'
import { Alert, Button, Drawer, Flex, Grid, Skeleton, Tag, Typography, theme } from 'antd'
import { DatabaseOutlined, GithubOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import {
  LeadOnlyTag,
  useListDocVersionsQuery,
  type DocPage,
  type DocVersionRow,
} from '@/entities/Doc'
import { getRouteDoc } from '@/shared/const/router'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'

const { Text } = Typography

/** The History drawer's width from `sm` (UI-SPEC "Layout dimensions"); full width below. */
const DRAWER_WIDTH = 400
/** A repo sync's or a generation's ref as the short form (`a1b2c3d`), like git prints it. */
const SHORT_REF = 7

interface RowProps {
  row: DocVersionRow
  /** The page's source: an authorless version of a generated page is the generator's (D-10). */
  source: string
  isCurrent: boolean
  onView: (version: number) => void
}

/**
 * One version (UI-SPEC "History drawer"): **Version {n}** with `Current` on the latest; the
 * author (avatar and name, or Repo and the short ref for a sync, or Generator and the short
 * commit sha on a generated page, Phase 11 D-10) and the time; the note, or `No note` /
 * `Synced from the repo` / `Generated from the schema`; `Lead only` when that version was
 * lead-only (D-19). Every name, note and ref is React text (T-05-41).
 */
const VersionRow = ({ row, source, isCurrent, onView }: RowProps) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const small: CSSProperties = { fontSize: token.fontSizeSM }
  const authorless = row.author === null
  const generated = source === 'generated'
  const SourceIcon = generated ? DatabaseOutlined : GithubOutlined
  return (
    <Flex
      vertical
      gap={4}
      data-testid="doc-version-row"
      style={{ padding: '12px 0', borderBottom: `1px solid ${token.colorBorderSecondary}` }}
    >
      <Flex gap={8} align="center" justify="space-between">
        <Flex gap={8} align="center" wrap style={{ minWidth: 0 }}>
          <Text strong>{t('docs.versionWord', { version: row.version })}</Text>
          {isCurrent && <Tag style={{ marginInlineEnd: 0 }}>{t('docs.current')}</Tag>}
          {row.visibility === 'lead' && <LeadOnlyTag />}
        </Flex>
        {!isCurrent && (
          <Button
            type="link"
            size="small"
            aria-label={t('docs.viewAria', { version: row.version })}
            onClick={() => onView(row.version)}
          >
            {t('docs.view')}
          </Button>
        )}
      </Flex>
      <Flex gap={8} align="center" wrap style={small}>
        {row.author ? (
          <Flex gap={4} align="center">
            <UserAvatar name={row.author.name} size={16} />
            <Text type="secondary" style={small}>
              {row.author.name}
            </Text>
          </Flex>
        ) : (
          <Flex gap={4} align="center">
            <SourceIcon aria-hidden style={{ color: token.colorTextSecondary }} />
            {/* The author labels are the generator's and the repo bot's names, not UI copy. */}
            <Text type="secondary" style={small}>
              {generated ? 'Generator' : 'Repo'}
            </Text>
            {row.source_ref && (
              <Text code style={small}>
                {row.source_ref.slice(0, SHORT_REF)}
              </Text>
            )}
          </Flex>
        )}
        <Text type="secondary" style={small}>
          {formatTimestamp(row.created_at, undefined, undefined, language)}
        </Text>
      </Flex>
      {authorless ? (
        <Text type="secondary" style={small}>
          {t(generated ? 'docs.generatedNote' : 'docs.syncedNote')}
        </Text>
      ) : row.change_note ? (
        <Text>{row.change_note}</Text>
      ) : (
        <Text type="secondary" style={small}>
          {t('docs.noNote')}
        </Text>
      )}
    </Flex>
  )
}

/** The drawer body: loaded only while the drawer is open, fresh on every opening. */
const HistoryBody = ({ page, onClose }: { page: DocPage; onClose: () => void }) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const navigate = useNavigate()
  const { currentData, isError, refetch } = useListDocVersionsQuery(
    { pageId: page.id },
    { refetchOnMountOrArgChange: true },
  )

  if (!currentData && isError) {
    return (
      <Alert
        type="error"
        showIcon
        title={t('docs.historyLoadError')}
        action={
          <Button size="small" onClick={() => void refetch()}>
            {t('docs.reloadHistory')}
          </Button>
        }
      />
    )
  }
  if (!currentData) {
    return <Skeleton active paragraph={{ rows: 4 }} />
  }

  // Newest first, whatever order the list arrives in. Every version, no paging (planner
  // assumption: revisit with "Show older versions" past 100).
  const rows = [...currentData.versions].sort((a, b) => b.version - a.version)
  const view = (version: number) => {
    onClose()
    navigate(getRouteDoc(currentData.path, undefined, version))
  }
  return (
    <div>
      {rows.map((row) => (
        <VersionRow
          key={row.version}
          row={row}
          source={page.source}
          isCurrent={row.version === currentData.current_version}
          onView={view}
        />
      ))}
      {rows.length === 1 && (
        <Text
          type="secondary"
          style={{ fontSize: token.fontSizeSM, display: 'block', marginTop: 12 }}
        >
          {t('docs.firstVersion')}
        </Text>
      )}
    </div>
  )
}

interface Props {
  page: DocPage
  open: boolean
  onClose: () => void
}

/**
 * A page's history (DOCS-02, D-05, UI-SPEC "History drawer", lead only): a right drawer, 400px
 * from `sm` and full width below, listing every version newest first. **View** opens an old
 * version at `/docs/<path>?version={n}` and closes the drawer.
 */
export const DocHistoryDrawer = ({ page, open, onClose }: Props) => {
  const { token } = theme.useToken()
  const { t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  return (
    <Drawer
      placement="right"
      size={screens.sm === false ? '100%' : DRAWER_WIDTH}
      open={open}
      onClose={onClose}
      title={
        <Flex vertical style={{ minWidth: 0 }}>
          <span>{t('docs.historyTitle')}</span>
          <Text
            type="secondary"
            ellipsis
            style={{ fontSize: token.fontSizeSM, fontWeight: 'normal' }}
          >
            {page.title}
          </Text>
        </Flex>
      }
    >
      {open && <HistoryBody page={page} onClose={onClose} />}
    </Drawer>
  )
}
