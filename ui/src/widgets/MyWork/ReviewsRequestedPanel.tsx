import { Card, Empty, Flex, Skeleton, Typography, theme } from 'antd'
import { PrRow, type TeamPr } from '@/entities/GitHub'
import { TicketKeyLinks } from '@/entities/Ticket'
import { useLanguageContext } from '@/shared/lib/language'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'

const { Text } = Typography

interface Props {
  /** `reviews` from `/me/work`, in the server's order; `undefined` while the first load runs. */
  items?: TeamPr[]
  /** `me.github_login` is set: picks the empty line (U13). */
  hasHandle: boolean
  /** The server's `today` (TEAM_TZ), for the requested-day labels. */
  today?: string
}

/**
 * "Reviews requested" on My work (D-26, DASH-02, UI-SPEC U13), under Waiting on you: the open
 * PRs whose review GitHub asked of me, each with its tickets, its author and the day it was
 * asked. When the list is empty and my GitHub handle is not set, it says why instead of a silent
 * "no reviews". Part of the `/me/work` call: the page drops it when that call fails.
 */
export const ReviewsRequestedPanel = ({ items, hasHandle, today }: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()

  let body
  if (!items) {
    body = <Skeleton active paragraph={{ rows: 2 }} />
  } else if (items.length === 0) {
    body = (
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={hasHandle ? t('myWork.noReviews') : t('myWork.reviewsNeedHandle')}
      />
    )
  } else {
    body = (
      <Flex vertical>
        {items.map((pr, i) => (
          <PrRow
            key={`${pr.repo}#${pr.number}`}
            pr={pr}
            first={i === 0}
            keySlot={<TicketKeyLinks keys={pr.ticket_keys} />}
            trailing={
              pr.requested_on && (
                <Text
                  type="secondary"
                  style={{ fontSize: token.fontSizeSM, marginInlineStart: 'auto' }}
                >
                  {t('myWork.requestedDay', {
                    day: today ? formatTeamDay(pr.requested_on, today, language) : pr.requested_on,
                  })}
                </Text>
              )
            }
          />
        ))}
      </Flex>
    )
  }

  return <Card title={t('myWork.reviewsRequested')}>{body}</Card>
}
