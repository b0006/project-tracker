import { useState } from 'react'
import { Alert, Button, Flex, Typography } from 'antd'
import { PlusOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { useGetRoadmapQuery, useListPhasesQuery } from '@/entities/Phase'
import { selectIsLead } from '@/entities/User'
import { PhaseEditor } from '@/features/EditPhase'
import { ImportRoadmapButton, ImportRoadmapModal } from '@/features/ImportRoadmap'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { useLanguageContext } from '@/shared/lib/language'
import { RoadmapOverview, RoadmapOverviewSkeleton } from '@/widgets/RoadmapOverview'
import { RoadmapTimeline } from '@/widgets/RoadmapTimeline'

const { Title, Text } = Typography

/**
 * `/roadmap` (D-11): the overview for every signed-in user. It always says what is going on:
 * loading, failed with a way to retry, empty, or the open phases. A lead gets New phase and
 * Import roadmap in the header and in the empty state, where Import roadmap is the primary action
 * (D-12, D-15, U33); members never see either (absent, not disabled; U26). The page owns the one
 * Import roadmap dialog and both buttons only open it: the empty state's button unmounts once the
 * first import fills the roadmap, and the dialog must stay open on its result.
 */
export const RoadmapPage = () => {
  const isLead = useSelector(selectIsLead)
  const { t } = useLanguageContext()
  useDocumentTitle(`${t('nav.roadmap')} · ${APP_NAME}`)
  // Ticket progress changes over MCP all day: refetch on focus, reconnect and every visit (U32).
  const { data, isError, refetch } = useGetRoadmapQuery(undefined, {
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  })
  // The timeline draws every numbered phase; the overview holds only the open ones and the last
  // closed, so the full list is read too (the editor's Depends on options share its cache). Until
  // it arrives, or if it fails, the timeline shows the phases the overview has.
  const { data: list } = useListPhasesQuery(
    { view: 'all' },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const [creating, setCreating] = useState(false)
  const [importing, setImporting] = useState(false)
  // The editor's default number and its Depends on options until the full list arrives.
  const known = data ? [...data.open, ...data.recently_closed, ...data.backlog] : []
  const newPhase = (
    <Button icon={<PlusOutlined />} onClick={() => setCreating(true)}>
      {t('roadmap.newPhase')}
    </Button>
  )

  let body
  if (isError && !data) {
    // One query feeds every section, so one Alert replaces the tiles and the sections.
    body = (
      <Alert
        type="error"
        showIcon
        title={t('roadmap.loadFailed')}
        description={t('roadmap.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('roadmap.reload')}</Button>}
      />
    )
  } else if (!data) {
    body = <RoadmapOverviewSkeleton />
  } else {
    body = (
      <RoadmapOverview
        data={data}
        isLead={isLead}
        timeline={
          <RoadmapTimeline
            phases={(list?.phases ?? [...data.open, ...data.recently_closed]).filter(
              (p) => !p.is_backlog,
            )}
            track={data.track}
            isLead={isLead}
          />
        }
        emptyActions={
          isLead ? (
            <>
              <ImportRoadmapButton primary onOpen={() => setImporting(true)} />
              {newPhase}
            </>
          ) : undefined
        }
      />
    )
  }

  return (
    <Flex vertical gap={16}>
      <Flex gap={16} justify="space-between" align="flex-start" wrap>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          <Title level={3} style={{ margin: 0 }}>
            {t('nav.roadmap')}
          </Title>
          <Text type="secondary">{t('roadmap.helper')}</Text>
        </div>
        {isLead && (
          <Flex gap={8} wrap>
            {newPhase}
            <ImportRoadmapButton onOpen={() => setImporting(true)} />
          </Flex>
        )}
      </Flex>
      {body}
      {isLead && (
        <PhaseEditor
          mode="create"
          phases={known}
          open={creating}
          onClose={() => setCreating(false)}
        />
      )}
      {isLead && <ImportRoadmapModal open={importing} onClose={() => setImporting(false)} />}
    </Flex>
  )
}
