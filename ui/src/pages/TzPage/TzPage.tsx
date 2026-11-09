import { Flex, Segmented, theme, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { useSearchParams } from 'react-router-dom'
import { useGetTzOverviewQuery } from '@/entities/TzItem'
import { selectIsLead } from '@/entities/User'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'
import { TzCoverage } from '@/widgets/TzCoverage'

const { Title, Text } = Typography

type Scope = 'required' | 'all'

const SCOPE_OPTIONS: { label: string; value: Scope }[] = [
  { label: 'Required', value: 'required' },
  { label: 'All items', value: 'all' },
]

/**
 * `/tz` (D-13): the ТЗ coverage for every signed-in user. Members read it; the lead's controls
 * arrive with later plans and hide by role (absent, not disabled).
 */
export const TzPage = () => {
  const { token } = theme.useToken()
  const isLead = useSelector(selectIsLead)
  useDocumentTitle(`ТЗ · ${APP_NAME}`)
  const [searchParams, setSearchParams] = useSearchParams()
  // Only the exact value `all` widens the scope; anything else is Required, as if absent (U27,
  // Contract 1: a bad URL param is ignored, never an error).
  const scope: Scope = searchParams.get('scope') === 'all' ? 'all' : 'required'
  // Ticket statuses, and the suggestions with them, change over MCP all day: refetch on focus,
  // reconnect and every visit (UI-SPEC U28).
  const { data } = useGetTzOverviewQuery(
    { scope },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )

  // The scope lives in the URL (absent = required); the other params stay as they are.
  const setScope = (next: Scope) =>
    setSearchParams((prev) => {
      const params = new URLSearchParams(prev)
      if (next === 'all') params.set('scope', 'all')
      else params.delete('scope')
      return params
    })

  return (
    <Flex vertical gap={16}>
      <Flex gap={16} justify="space-between" align="flex-start" wrap>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          <Title level={3} style={{ margin: 0 }}>
            ТЗ coverage
          </Title>
          <Text type="secondary">
            The organizer&apos;s spec, item by item: what is built, what has tickets and what nobody
            has picked up yet.
          </Text>
        </div>
        <Flex vertical gap={4}>
          {/* AntD draws the selected segment on colorBgElevated, never colorPrimary (UI-SPEC). */}
          <Segmented<Scope>
            aria-label="Scope"
            options={SCOPE_OPTIONS}
            value={scope}
            onChange={setScope}
          />
          {scope === 'required' ? (
            <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
              Optional items (VOICE) are left out.
            </Text>
          ) : null}
        </Flex>
      </Flex>
      {data ? <TzCoverage data={data} isLead={isLead} /> : null}
    </Flex>
  )
}
