import { useMemo } from 'react'
import { App, Card, Flex, Select, Space, Typography, theme } from 'antd'
import { FileDoneOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { usePatchTicketMutation, type Ticket, type TicketTzItem } from '@/entities/Ticket'
import { TzCode, TzStatusTag, useListTzItemsQuery } from '@/entities/TzItem'
import { GENERIC_ERROR, errorMessage, getErrorCode } from '@/shared/api'
import { getRouteTz } from '@/shared/const/router'
import { buildTzOptions, matchTzOption, type TzOption, type TzOptionGroup } from './tzOptions'

const { Text } = Typography

interface Props {
  ticket: Ticket
}

/** One linked item: the code (a link to its `/tz?item=` view) and status, then its text. */
const TzRow = ({ item }: { item: TicketTzItem }) => (
  <li>
    <Flex vertical gap={4}>
      <Flex wrap gap={4} align="center">
        <TzCode code={item.code} to={getRouteTz({ item: item.code })} />
        <TzStatusTag status={item.status} />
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

/**
 * The ticket page ТЗ card (D-14, UI-SPEC "Ticket page ТЗ card", U17-U21, Contract 6): the items
 * the ticket implements, then a search picker that links one more per pick. Every active user who
 * may edit the ticket edits its links (D-10: an ordinary ticket field). The rows come from the
 * ticket's own `tz_items`, in the server's (spec) order, so they render before the options load.
 * Each change PATCHes the whole `tz_refs` list built from the cached ticket; the PATCH answer is
 * written into that cache (entities/Ticket), so a quick second pick builds on the first.
 */
export const EditTicketTz = ({ ticket }: Props) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [patch] = usePatchTicketMutation()
  const { data } = useListTzItemsQuery({ scope: 'all' })

  const items = useMemo(() => ticket.tz_items ?? [], [ticket.tz_items])
  const refs = useMemo(() => ticket.tz_refs ?? items.map((i) => i.code), [ticket.tz_refs, items])
  const options = useMemo(
    () => buildTzOptions(data?.items ?? [], new Set(refs)),
    [data, refs],
  )

  const send = async (tzRefs: string[]) => {
    try {
      await patch({ id: ticket.id, patch: { tz_refs: tzRefs } }).unwrap()
    } catch (e) {
      const copy = errorMessage(getErrorCode(e))
      message.error(copy === GENERIC_ERROR ? 'Update failed' : copy)
    }
  }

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
        {count > 0 ? (
          <ul
            aria-label="Linked ТЗ items"
            style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }}
          >
            {items.map((item) => (
              <TzRow key={item.code} item={item} />
            ))}
          </ul>
        ) : (
          <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
            No ТЗ items linked yet.
          </Text>
        )}
        <Select<string | null, TzOption | TzOptionGroup>
          aria-label="Link a ТЗ item"
          placeholder="Link a ТЗ item…"
          value={null}
          showSearch={{ filterOption: matchTzOption }}
          options={options}
          notFoundContent="No ТЗ item matches."
          popupMatchSelectWidth={false}
          styles={{ popup: { root: { maxWidth: 'min(480px, calc(100vw - 32px))' } } }}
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
            if (typeof code === 'string' && code) void send([...refs, code])
          }}
        />
        {count > 0 && (
          <Link to={getRouteTz()} style={{ fontSize: token.fontSizeSM }}>
            View all on the ТЗ page
          </Link>
        )}
      </Flex>
    </Card>
  )
}
