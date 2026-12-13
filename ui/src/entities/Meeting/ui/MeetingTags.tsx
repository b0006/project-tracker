import { useId } from 'react'
import { Button, Tag, Tooltip, Typography, theme } from 'antd'
import { StopOutlined, VideoCameraOutlined } from '@ant-design/icons'
import { counted } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'
import { formatClock } from '@/shared/lib/timeZone'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'
import type { RsvpCounts as RsvpCountsData } from '@/shared/api'
import { formatMeetingDate, kindLabel } from '../lib/formatMeetingTime'
import { JOIN_EARLY_MS, isSafeCallUrl } from '../lib/meetingState'

const { Text } = Typography

const TAG = { marginInlineEnd: 0 } as const

/** The kind tag: neutral, worded (U14). */
export const KindTag = ({ kind }: { kind: string }) => {
  const { language } = useLanguageContext()
  return <Tag style={TAG}>{kindLabel(kind, language)}</Tag>
}

interface StatusProps {
  /** `scheduled` | `moved` | `skipped` | `cancelled` (the server's occurrence status). */
  status: string
  /** The occurrence is on now (start ≤ now < end, from the page's minute clock). */
  inProgress?: boolean
  /** The original UTC start of a moved occurrence. */
  movedFrom?: string | null
  /** The viewer's zone, for the Moved tooltip. */
  viewerZone: string | null | undefined
  now: number
}

/**
 * The one status tag of a row (U15): **Cancelled** (neutral, `StopOutlined`), **Skipped**
 * (neutral, leads only: members never get skipped rows), **Now** (success) while it is on, or
 * **Moved** (warning, outlined) with the original time in the viewer's zone in a tooltip. Nothing
 * for a plain scheduled occurrence.
 */
export const MeetingStatusTag = ({ status, inProgress, movedFrom, viewerZone, now }: StatusProps) => {
  const { language, t } = useLanguageContext()
  if (status === 'cancelled') {
    return (
      <Tag icon={<StopOutlined aria-hidden />} style={TAG}>
        {t('meetings.statusCancelled')}
      </Tag>
    )
  }
  if (status === 'skipped') return <Tag style={TAG}>{t('meetings.statusSkipped')}</Tag>
  if (inProgress) {
    return (
      <Tag color="success" style={TAG}>
        {t('meetings.statusNow')}
      </Tag>
    )
  }
  if (status === 'moved') {
    const from = movedFrom
      ? t('meetings.movedFrom', {
          day: formatMeetingDate(movedFrom, viewerZone, now, language),
          clock: formatClock(new Date(movedFrom), viewerZone),
        })
      : undefined
    const tag = (
      <Tag color="warning" variant="outlined" style={TAG} tabIndex={from ? 0 : undefined}>
        {t('meetings.statusMoved')}
      </Tag>
    )
    return from ? <Tooltip title={from}>{tag}</Tooltip> : tag
  }
  return null
}

/**
 * The answer counts of a row (12px secondary): `{n} going · {n} maybe · {n} can't` without the
 * zero parts, then ` · {n} no answer` when not zero; `No answers yet` when nobody answered.
 */
export const RsvpCounts = ({ counts }: { counts: RsvpCountsData }) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const parts = [
    counts.going > 0
      ? counted(counts.going, language, {
          one: 'going',
          many: 'going',
          ruOne: 'пойдёт',
          ruFew: 'пойдут',
          ruMany: 'пойдут',
        })
      : null,
    counts.maybe > 0
      ? counted(counts.maybe, language, {
          one: 'maybe',
          many: 'maybe',
          ruOne: 'может',
          ruFew: 'могут',
          ruMany: 'могут',
        })
      : null,
    counts.cant > 0
      ? counted(counts.cant, language, {
          one: "can't",
          many: "can't",
          ruOne: 'не сможет',
          ruFew: 'не смогут',
          ruMany: 'не смогут',
        })
      : null,
  ].filter((p): p is string => p !== null)
  const text =
    parts.length === 0
      ? t('meetings.noAnswersYet')
      : [
          ...parts,
          ...(counts.none > 0
            ? [
                counted(counts.none, language, {
                  one: 'no answer',
                  many: 'no answer',
                  ruOne: 'не ответил',
                  ruFew: 'не ответили',
                  ruMany: 'не ответили',
                }),
              ]
            : []),
        ].join(' · ')
  return (
    <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
      {text}
    </Text>
  )
}

interface JoinProps {
  /** The call link; rendered only when it starts with `https://` (U18). */
  url: string | null | undefined
  /** UTC ISO start and end of the occurrence. */
  start: string
  end: string
  /** The page's minute clock. */
  now: number
}

/**
 * **Join** / **Join now** (U16): an anchor to the call link in a new tab, only for an `https://`
 * link and not once the occurrence is over. Primary **Join now** from 15 minutes before the start
 * until the end, else the default **Join**.
 */
export const JoinButton = ({ url, start, end, now }: JoinProps) => {
  const hintId = useId()
  const { t } = useLanguageContext()
  const startMs = Date.parse(start)
  const endMs = Date.parse(end)
  if (!isSafeCallUrl(url) || !(now < endMs)) return null
  const soon = now >= startMs - JOIN_EARLY_MS
  return (
    <>
      <Button
        type={soon ? 'primary' : 'default'}
        icon={<VideoCameraOutlined aria-hidden />}
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        aria-describedby={hintId}
      >
        {soon ? t('meetings.joinNow') : t('meetings.join')}
      </Button>
      <VisuallyHidden id={hintId}>{t('meetings.opensNewTab')}</VisuallyHidden>
    </>
  )
}
