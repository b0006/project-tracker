import { Alert, Button, Flex, Segmented, theme, Typography } from 'antd'
import { useSelector } from 'react-redux'
import { useSearchParams } from 'react-router-dom'
import {
  TZ_STATUSES,
  normaliseTzCode,
  normaliseTzSection,
  useGetTzOverviewQuery,
  type TzStatus,
} from '@/entities/TzItem'
import { selectIsLead } from '@/entities/User'
import { ImportTzButton } from '@/features/ImportTz'
import { APP_NAME } from '@/shared/const/app'
import { useDocumentTitle } from '@/shared/lib/hooks'
import {
  TzCoverage,
  TzCoverageSkeleton,
  type TzFilters,
  type TzItemTarget,
  type TzItemsNav,
  type TzScope,
} from '@/widgets/TzCoverage'

const { Title, Text } = Typography

type Scope = TzScope

const SCOPE_OPTIONS: { label: string; value: Scope }[] = [
  { label: 'Required', value: 'required' },
  { label: 'All items', value: 'all' },
]

/** `q` longer than this is ignored as if absent (the server's cap). */
const Q_MAX = 200

const isTzStatus = (v: string | null): v is TzStatus =>
  v !== null && (TZ_STATUSES as readonly string[]).includes(v)

/**
 * The Items filters from the URL (UI-SPEC Contract 1). An invalid value is ignored as if absent,
 * never an error: `section` through the ASCII-checked section regex (`chat` reads as CHAT),
 * `status` one of the four, the flags only as `1`, `q` up to 200 characters.
 */
const parseFilters = (params: URLSearchParams): TzFilters => {
  const q = params.get('q') ?? ''
  const status = params.get('status')
  return {
    section: normaliseTzSection(params.get('section') ?? ''),
    status: isTzStatus(status) ? status : null,
    uncovered: params.get('uncovered') === '1',
    differs: params.get('differs') === '1',
    q: q.length <= Q_MAX ? q : '',
  }
}

/**
 * `?item=`: the raw param and its code through `normaliseTzCode` (null when malformed, so no
 * request is built from it). An empty param is absent.
 */
const parseItem = (params: URLSearchParams): TzItemTarget | null => {
  const raw = params.get('item')
  if (raw === null || raw.trim() === '') return null
  return { raw, code: normaliseTzCode(raw) }
}

const FILTER_KEYS = ['section', 'status', 'uncovered', 'differs', 'q'] as const

/** Writes one filter into the URL params: flags as `1`, and an empty value removes the key. */
const writeFilter = <K extends keyof TzFilters>(
  params: URLSearchParams,
  key: K,
  value: TzFilters[K],
) => {
  if (value === null || value === false || value === '') params.delete(key)
  else params.set(key, value === true ? '1' : String(value))
}

/**
 * `/tz` (D-13): the ТЗ coverage for every signed-in user. It always says what is going on:
 * loading, failed with a way to retry, no ТЗ yet, or the coverage (with a warning when a refresh
 * failed). Members read it; the lead's controls (Import ТЗ in the header and in the empty page,
 * the status Selects) hide by role (absent, not disabled).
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
  // `currentData`: the answer for this scope only, so a switch never shows the other scope's
  // numbers under the new choice (the skeleton shows until the answer lands). A failed refetch
  // of the same scope keeps it.
  const { currentData: data, isError, refetch } = useGetTzOverviewQuery(
    { scope },
    { refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true },
  )
  const reload = <Button onClick={() => void refetch()}>Reload coverage</Button>

  // The scope lives in the URL (absent = required); the other params stay as they are.
  const setScope = (next: Scope) =>
    setSearchParams((prev) => {
      const params = new URLSearchParams(prev)
      if (next === 'all') params.set('scope', 'all')
      else params.delete('scope')
      return params
    })

  // The Items filters and `?item=` live in the URL too (U9): a filtered view is a shareable link.
  // Clicks push a history entry; typing in search replaces it.
  const updateParams = (mutate: (params: URLSearchParams) => void, replace = false) =>
    setSearchParams(
      (prev) => {
        const params = new URLSearchParams(prev)
        mutate(params)
        return params
      },
      { replace },
    )
  const items: TzItemsNav = {
    scope,
    isLead,
    filters: parseFilters(searchParams),
    item: parseItem(searchParams),
    onFiltersChange: (patch, options) =>
      updateParams((params) => {
        params.delete('item')
        for (const key of FILTER_KEYS) {
          if (key in patch) writeFilter(params, key, patch[key] as TzFilters[typeof key])
        }
      }, options?.replace),
    onClearFilters: () =>
      updateParams((params) => {
        params.delete('item')
        for (const key of FILTER_KEYS) params.delete(key)
      }),
    onShowAllItems: () => updateParams((params) => params.delete('item')),
  }

  let body
  if (isError && !data) {
    // One query feeds the tiles, Sections and Uncovered, so one Alert replaces all three.
    body = (
      <Alert
        type="error"
        showIcon
        title="Couldn't load the ТЗ coverage."
        description="Check your connection and try again."
        action={reload}
      />
    )
  } else if (!data) {
    body = <TzCoverageSkeleton />
  } else {
    // The empty state ("No ТЗ yet") is the widget's, and with it the items request is skipped.
    body = (
      <TzCoverage
        data={data}
        isLead={isLead}
        emptyActions={isLead ? <ImportTzButton primary /> : undefined}
        items={items}
      />
    )
  }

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
        <Flex gap={8} align="flex-start" wrap>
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
          {/* The lead's import, after the scope switch (D-12); members never see it. */}
          {isLead && <ImportTzButton />}
        </Flex>
      </Flex>
      {isError && data ? (
        // A failed background refetch: keep the last good coverage, but say it may be out of
        // date. It goes once a fetch succeeds (isError clears).
        <Alert
          type="warning"
          showIcon
          title="Couldn't refresh the ТЗ."
          description="What you see may be out of date. Check your connection and try again."
          action={reload}
        />
      ) : null}
      {body}
    </Flex>
  )
}
