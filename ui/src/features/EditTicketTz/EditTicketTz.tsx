import { useMemo, useRef, type ReactNode } from 'react'
import { App, Button, Card, Flex, Grid, Select, Space, Typography, theme } from 'antd'
import { CloseOutlined, FileDoneOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { usePatchTicketMutation, type Ticket, type TicketTzItem } from '@/entities/Ticket'
import { TzCode, TzStatusTag, useListTzItemsQuery } from '@/entities/TzItem'
import { errorMessage, getErrorCode, getErrorExtra, hasErrorCopy } from '@/shared/api'
import { getRouteTz } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { translate } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { buildTzOptions, matchTzOption, type TzOption, type TzOptionGroup } from './tzOptions'

const { Text } = Typography

// The server's cap on a ticket's ТЗ links (`tz_refs` holds at most 30 codes, D-10; more is 422
// `invalid_tz_refs`). The picker stops here instead of sending a list the server refuses.
const MAX_TZ_REFS = 30

const isStringList = (v: unknown): v is string[] =>
  Array.isArray(v) && v.every((c) => typeof c === 'string')

/**
 * The toast for a failed PATCH (UI-SPEC "Ticket page ТЗ card" Error): the code's one static line,
 * and for `unknown_tz_items` the codes the server named beside it, as React text (T-05.3-28). A
 * code without a line reads Update failed, as in the sidebar.
 */
const patchErrorContent = (error: unknown, language: Language): ReactNode => {
  const code = getErrorCode(error)
  if (!hasErrorCopy(code)) return translate(language, 'ticket.updateFailed')
  const line = errorMessage(code, language)
  const { codes } = getErrorExtra(error)
  if (code === 'unknown_tz_items' && isStringList(codes) && codes.length > 0) {
    return (
      <>
        {line} {codes.join(', ')}
      </>
    )
  }
  return line
}

interface RowProps {
  item: TicketTzItem
  disabled: boolean
  compact: boolean
  onUnlink: (code: string) => void
}

/**
 * One linked item (U19): the code (a link to its `/tz?item=` view), the status and, at the right,
 * the unlink button; then the text in a 3-line clamp with the full text as its title.
 */
const TzRow = ({ item, disabled, compact, onUnlink }: RowProps) => {
  const { t } = useLanguageContext()
  const unlinkLabel = t('ticketTz.unlinkAria', { code: item.code })
  return (
    <li>
      <Flex vertical gap={4}>
        <Flex gap={8} align="flex-start" justify="space-between">
          <Flex wrap gap={4} align="center" style={{ minWidth: 0 }}>
            <TzCode code={item.code} to={getRouteTz({ item: item.code })} />
            <TzStatusTag status={item.status} />
          </Flex>
          <Button
            type="text"
            // Small from md; the default 32px target below it (UI-SPEC 320px rules).
            size={compact ? 'small' : 'middle'}
            icon={<CloseOutlined aria-hidden />}
            aria-label={unlinkLabel}
            title={unlinkLabel}
            disabled={disabled}
            onClick={() => onUnlink(item.code)}
            style={{ flex: 'none' }}
          />
        </Flex>
        <div
          lang="ru"
          title={item.text}
          style={{
            display: '-webkit-box',
            WebkitLineClamp: 3,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
            overflowWrap: 'anywhere',
          }}
        >
          {item.text}
        </div>
      </Flex>
    </li>
  )
}

interface Props {
  ticket: Ticket
}

/**
 * The ticket page ТЗ card (D-14, UI-SPEC "Ticket page ТЗ card", U17-U21, Contract 6): the items
 * the ticket implements, then a search picker that links one more per pick. Every active user who
 * may edit the ticket edits its links (D-10: an ordinary ticket field). The rows come from the
 * ticket's own `tz_items`, in the server's (spec) order, so they render before the options load.
 * Each change PATCHes the whole `tz_refs` list built from the cached ticket; the PATCH answer is
 * written into that cache (entities/Ticket), so a quick second pick builds on the first, and every
 * control is disabled while a PATCH runs. A failed PATCH still invalidates the ticket, so the
 * refetch shows the server's list.
 */
export const EditTicketTz = ({ ticket }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const screens = Grid.useBreakpoint()
  const [patch, { isLoading: saving }] = usePatchTicketMutation()
  const {
    data,
    isLoading: optionsLoading,
    isError: optionsFailed,
    refetch: refetchOptions,
  } = useListTzItemsQuery({ scope: 'all' })
  const optionsError = optionsFailed && !data
  const allItems = useMemo(() => (Array.isArray(data?.items) ? data.items : null), [data])
  // The options answered and there is nothing to link: no ТЗ has been imported yet.
  const noTz = allItems !== null && allItems.length === 0

  const items = useMemo(() => ticket.tz_items ?? [], [ticket.tz_items])
  const refs = useMemo(() => ticket.tz_refs ?? items.map((i) => i.code), [ticket.tz_refs, items])
  const options = useMemo(() => buildTzOptions(allItems ?? [], new Set(refs)), [allItems, refs])
  const atCap = refs.length >= MAX_TZ_REFS

  // `saving` disables the controls only after React re-renders, so a second pick can land in the
  // gap (a click on the closing dropdown) and would PATCH a list built before the first answer,
  // unlinking the first pick (UAT 7). This ref is set before the request starts and ignores any
  // change until the answer is in the cache.
  const inFlight = useRef(false)
  const send = async (tzRefs: string[]) => {
    if (inFlight.current) return
    inFlight.current = true
    try {
      await patch({ id: ticket.id, patch: { tz_refs: tzRefs } }).unwrap()
    } catch (e) {
      message.error(patchErrorContent(e, language))
    } finally {
      inFlight.current = false
    }
  }
  const link = (code: string) => {
    if (!refs.includes(code)) void send([...refs, code])
  }
  const unlink = (code: string) => void send(refs.filter((c) => c !== code))

  const small = { fontSize: token.fontSizeSM }
  const count = items.length
  return (
    <Card
      size="small"
      title={
        <Space size={8}>
          <FileDoneOutlined aria-hidden />
          ТЗ
          {count > 0 && (
            <Text type="secondary" style={{ fontSize: token.fontSize }}>
              {count}
            </Text>
          )}
        </Space>
      }
    >
      <Flex vertical gap={8}>
        {count > 0 && (
          <ul
            aria-label={t('ticketTz.listAria')}
            style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }}
          >
            {items.map((item) => (
              <TzRow
                key={item.code}
                item={item}
                disabled={saving}
                compact={Boolean(screens.md)}
                onUnlink={unlink}
              />
            ))}
          </ul>
        )}
        {noTz ? (
          <Text type="secondary" style={small}>
            {t('ticketTz.noItems')}
          </Text>
        ) : (
          <>
            {count === 0 && (
              <Text type="secondary" style={small}>
                {t('ticketTz.noneLinked')}
              </Text>
            )}
            <div>
              <Select<string | null, TzOption | TzOptionGroup>
                aria-label={t('ticketTz.linkAria')}
                placeholder={optionsError ? t('ticketTz.loadFailed') : t('ticketTz.linkPlaceholder')}
                value={null}
                showSearch={{ filterOption: matchTzOption }}
                options={optionsError ? [] : options}
                notFoundContent={t('ticketTz.noMatch')}
                loading={optionsLoading || saving}
                disabled={optionsLoading || optionsError || saving || atCap}
                // Wider than the ~300px column, never wider than the screen (UI-SPEC 320px). The
                // picker starts ~37px in on a phone (page + card padding), so 100vw - 48px keeps a
                // left-aligned popup on screen; 32px let AntD shift it 5px past the left edge (UAT 6).
                popupMatchSelectWidth={false}
                styles={{ popup: { root: { maxWidth: 'min(480px, calc(100vw - 48px))' } } }}
                style={{ width: '100%' }}
                optionRender={(o) => (
                  <span
                    lang="ru"
                    title={typeof o.data.title === 'string' ? o.data.title : undefined}
                    style={{
                      display: 'block',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {o.label}
                  </span>
                )}
                onChange={(code) => {
                  if (typeof code === 'string' && code) link(code)
                }}
              />
              {optionsError && (
                <Button type="link" size="small" onClick={() => void refetchOptions()}>
                  {t('ticketTz.reload')}
                </Button>
              )}
              {atCap && (
                <div>
                  <Text type="secondary" style={small}>
                    {t('ticketTz.cap')}
                  </Text>
                </div>
              )}
            </div>
          </>
        )}
        {count > 0 && (
          <Link to={getRouteTz()} style={small}>
            {t('ticketTz.viewAll')}
          </Link>
        )}
      </Flex>
    </Card>
  )
}
