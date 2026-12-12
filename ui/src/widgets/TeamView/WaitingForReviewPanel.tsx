import { Card, Empty, Flex, Typography, theme } from 'antd'
import { PrRow, type TeamPr } from '@/entities/GitHub'
import { daysWord } from '@/entities/Team'
import { TicketKeyLinks } from '@/entities/Ticket'
import { useLanguageContext } from '@/shared/lib/language'

const { Text } = Typography

interface Props {
  /** `prs_waiting_review` from the team status, oldest first; rendered in that order. */
  items: TeamPr[]
}

/**
 * The team's ready PRs that nobody has approved yet (D-26, DASH-03, UI-SPEC U11), under Stuck:
 * like Stuck, a flag on work, never on a person. Rows come in the server's order (oldest first)
 * and the waiting age is the server's number of team days; the browser does no date math. Part
 * of the team status call, so its loading and error states are the page's.
 */
export const WaitingForReviewPanel = ({ items }: Props) => {
  const { token } = theme.useToken()
  const { t, language } = useLanguageContext()
  const small = { fontSize: token.fontSizeSM }
  /** `Waiting since today` / `Waiting 1 day` / `Waiting 3 days`, from the server's team days. */
  const waitingAge = (days: number | null | undefined) => {
    if (days == null) return null
    return days <= 0
      ? t('team.waitingToday')
      : t('team.waitingDays', { days: daysWord(days, language) })
  }

  return (
    <Card title={t('team.waitingForReview')}>
      <Flex vertical gap={8}>
        <Text type="secondary" style={small}>
          {t('team.waitingSubtitle')}
        </Text>
        {items.length === 0 ? (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('team.noWaitingPrs')} />
        ) : (
          <Flex vertical>
            {items.map((pr, i) => {
              const age = waitingAge(pr.waiting_days)
              return (
                <PrRow
                  key={`${pr.repo}#${pr.number}`}
                  pr={pr}
                  first={i === 0}
                  keySlot={<TicketKeyLinks keys={pr.ticket_keys} />}
                  trailing={
                    age && (
                      <Text type="secondary" style={{ ...small, marginInlineStart: 'auto' }}>
                        {age}
                      </Text>
                    )
                  }
                />
              )
            })}
          </Flex>
        )}
      </Flex>
    </Card>
  )
}
