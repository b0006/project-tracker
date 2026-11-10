import { useEffect, useId, useRef, useState } from 'react'
import {
  Alert,
  App,
  Button,
  Collapse,
  Flex,
  Grid,
  Modal,
  Popconfirm,
  Skeleton,
  Space,
  Typography,
  theme,
} from 'antd'
import { CalendarOutlined, CheckCircleOutlined } from '@ant-design/icons'
import {
  useCreateCalendarFeedMutation,
  useDeleteCalendarFeedMutation,
  useGetCalendarFeedQuery,
} from '@/entities/Meeting'
import { errorMessage, getErrorCode } from '@/shared/api'
import { formatTimestamp } from '@/shared/lib/formatTimestamp'
import { OneTimeSecret } from '@/shared/ui/OneTimeSecret'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Text } = Typography

/**
 * The reveal's data: the feed URL and its `webcal://` twin. Component state only, never Redux,
 * the RTK cache, the URL or storage (D-26, T-07-62).
 */
export interface CalendarLink {
  url: string
  webcalUrl: string
}

/** Google's one-click subscribe: the encoded `webcal://` URL as `cid` (UI-SPEC "Calendar link reveal"). */
const googleHref = (webcalUrl: string) =>
  `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalUrl)}`

interface RevealProps {
  open: boolean
  link: CalendarLink | null
  /** The only exit: "I've copied the link". */
  onDone: () => void
  /** Runs after the close animation; the owner drops the URLs here. */
  afterClose: () => void
}

/** The reveal's body; it puts the focus on **Copy link** once it is on the page (Contract 12). */
const RevealBody = ({ link }: { link: CalendarLink }) => {
  const screens = Grid.useBreakpoint()
  const phone = !screens.sm
  const newTabId = useId()
  const bodyRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const timer = setTimeout(() => bodyRef.current?.querySelector<HTMLButtonElement>('button')?.focus(), 0)
    return () => clearTimeout(timer)
  }, [])

  const steps = [
    {
      key: 'google',
      label: 'Google Calendar',
      children: (
        <Text>
          On a computer, open Google Calendar. Next to <Text strong>Other calendars</Text>, press{' '}
          <Text strong>+</Text>, then <Text strong>From URL</Text>. Paste the link and press{' '}
          <Text strong>Add calendar</Text>. Google refreshes it every few hours.
        </Text>
      ),
    },
    {
      key: 'apple',
      label: 'Apple Calendar',
      children: (
        <Text>
          Press <Text strong>Open in Apple Calendar</Text> above, or in Calendar choose{' '}
          <Text strong>File → New Calendar Subscription</Text> and paste the link. Set{' '}
          <Text strong>Auto-refresh</Text> to <Text strong>Every hour</Text>.
        </Text>
      ),
    },
    {
      key: 'outlook',
      label: 'Outlook',
      children: (
        <Text>
          In Outlook on the web, choose <Text strong>Add calendar → Subscribe from web</Text>, paste
          the link, name it and press <Text strong>Import</Text>.
        </Text>
      ),
    },
  ]

  return (
    <Flex vertical gap={16} ref={bodyRef} style={{ minWidth: 0 }}>
      <OneTimeSecret
        value={link.url}
        label="Calendar link"
        warningTitle="Copy this link now. It's shown only once."
        warningBody="Anyone with this link can see your meetings' titles, times, agendas and call links. Keep it to yourself."
        copyLabel="Copy link"
        copiedMessage="Calendar link copied."
        copyFailedMessage="Couldn't copy. Select the link and copy it by hand."
      />
      {/* Anchors to a new tab (T-07-63), here only while the modal is open: destroyOnHidden. */}
      <Flex wrap gap={8} vertical={phone}>
        <Button
          href={googleHref(link.webcalUrl)}
          target="_blank"
          rel="noopener noreferrer"
          aria-describedby={newTabId}
          block={phone}
        >
          Add to Google Calendar
        </Button>
        <Button
          href={link.webcalUrl}
          target="_blank"
          rel="noopener noreferrer"
          aria-describedby={newTabId}
          block={phone}
        >
          Open in Apple Calendar
        </Button>
        <VisuallyHidden id={newTabId}>(opens in a new tab)</VisuallyHidden>
      </Flex>
      <Collapse defaultActiveKey={['google']} items={steps} />
    </Flex>
  )
}

/**
 * "Your calendar link" (D-26, U37, U38): the feed URL the server answers once. 720px, no close
 * icon, no mask or Esc close, and the only exit is **I've copied the link**; `destroyOnHidden`
 * takes the URL and the two anchors out of the DOM, and the owner drops them on `afterClose`.
 */
export const CalendarLinkReveal = ({ open, link, onDone, afterClose }: RevealProps) => (
  <Modal
    open={open}
    width={720}
    title="Your calendar link"
    closable={false}
    mask={{ closable: false }}
    keyboard={false}
    destroyOnHidden
    afterClose={afterClose}
    footer={
      <Button type="primary" onClick={onDone}>
        I've copied the link
      </Button>
    }
  >
    {link && <RevealBody link={link} />}
  </Modal>
)

/**
 * Settings → Meetings → Calendar subscription (D-26, U37-U39; Interaction Contract 9), from
 * `GET /calendar/feed` (which never carries the token). Not active (also after a lead reset or a
 * deactivation, 07-15): the body and **Subscribe**. Active: "Subscribed since … · last fetched …"
 * (or "· not fetched yet"), **Regenerate link** (Popconfirm, then the same POST: the old link is
 * dead at once) and **Revoke link** (danger Popconfirm, `DELETE`). The POST's answer is read once,
 * the request is `reset()` at once so the RTK mutation cache never holds it, and the URLs live only
 * in this component's state until the reveal's `afterClose`.
 */
export const SubscribeCalendar = () => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const phone = !screens.sm
  const { data: feed, isError, isFetching, refetch } = useGetCalendarFeedQuery()
  const [createFeed] = useCreateCalendarFeedMutation()
  const [deleteFeed] = useDeleteCalendarFeedMutation()
  const [issuing, setIssuing] = useState(false)
  const [link, setLink] = useState<CalendarLink | null>(null)
  const [revealOpen, setRevealOpen] = useState(false)
  // A second POST would revoke the first link, and answers out of order would reveal a dead one:
  // one request at a time, whatever the Button's `loading` has caught up with (R1 IN-01).
  const busy = useRef(false)

  const issue = async () => {
    if (busy.current) return
    busy.current = true
    setIssuing(true)
    try {
      const req = createFeed()
      // Read the URLs once, then drop them from the mutation cache through the request's own
      // handle (T-07-62). From here on they live only in this component's state.
      const res = await req.unwrap().finally(() => req.reset())
      setLink({ url: res.url, webcalUrl: res.webcal_url })
      setRevealOpen(true)
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      busy.current = false
      setIssuing(false)
    }
  }

  // The Popconfirm's OK stays loading until this settles; the status refetches through the tag.
  const revoke = async () => {
    try {
      await deleteFeed().unwrap()
      message.success('Calendar link turned off.')
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    }
  }

  const reveal = (
    <CalendarLinkReveal
      open={revealOpen}
      link={link}
      onDone={() => setRevealOpen(false)}
      afterClose={() => {
        setLink(null)
        void refetch()
      }}
    />
  )

  let body
  if (!feed) {
    body = isError ? (
      <Alert
        type="error"
        showIcon
        title="Couldn't load your calendar link."
        description="Check your connection and try again."
        action={
          <Button size="small" loading={isFetching} onClick={() => void refetch()}>
            Reload calendar link
          </Button>
        }
      />
    ) : (
      <Skeleton active title={false} paragraph={{ rows: 2 }} />
    )
  } else if (!feed.active) {
    body = (
      <Flex vertical gap={8} align={phone ? 'stretch' : 'flex-start'}>
        <Text type="secondary">
          Add your meetings to Google Calendar, Apple Calendar or Outlook. They update by
          themselves, about once an hour.
        </Text>
        <Button
          type="primary"
          icon={<CalendarOutlined />}
          loading={issuing}
          block={phone}
          onClick={() => void issue()}
        >
          Subscribe
        </Button>
      </Flex>
    )
  } else {
    const fetched = feed.last_fetched_at
      ? ` · last fetched ${formatTimestamp(feed.last_fetched_at)}`
      : ' · not fetched yet'
    body = (
      <Flex vertical gap={8}>
        <Space size={4} align="start">
          <CheckCircleOutlined aria-hidden style={{ color: token.colorSuccess }} />
          <Text>{`Subscribed since ${feed.created_at ? formatTimestamp(feed.created_at) : '—'}${fetched}`}</Text>
        </Space>
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          The link is shown only once. Lost it? Get a new one; the old one stops working.
        </Text>
        <Flex wrap gap={8} vertical={phone}>
          <Popconfirm
            trigger="click"
            title="Get a new calendar link?"
            description="The old link stops working. Calendars using it stop updating until you add the new one."
            okText="Regenerate link"
            cancelText="Keep this link"
            onConfirm={issue}
          >
            <Button loading={issuing} block={phone}>
              Regenerate link
            </Button>
          </Popconfirm>
          <Popconfirm
            trigger="click"
            title="Turn off your calendar link?"
            description="Calendars using it stop updating. Meetings already there may stay until you remove the calendar."
            okText="Revoke link"
            cancelText="Keep it"
            okButtonProps={{ danger: true }}
            onConfirm={revoke}
          >
            <Button danger block={phone}>
              Revoke link
            </Button>
          </Popconfirm>
        </Flex>
      </Flex>
    )
  }

  return (
    <Flex vertical gap={8}>
      <Text strong>Calendar subscription</Text>
      {body}
      {reveal}
    </Flex>
  )
}
