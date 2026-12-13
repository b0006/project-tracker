import type { CSSProperties, ReactNode } from 'react'
import { Card, Flex, Tag, Typography, theme } from 'antd'
import { DailyStatusLine } from '@/entities/Daily'
import { CiTag, PrRow, PrStateTag, ReviewTag } from '@/entities/GitHub'
import { StuckReasonTags, relativeDay, type TeamDaily, type TeamPerson, type TeamTicket } from '@/entities/Team'
import { TicketKeyLinks } from '@/entities/Ticket'
import { LimitOverrideTag, OverWipTag } from '@/entities/Wip'
import type { Language } from '@/shared/const/languages'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { TeamTicketRow } from './TeamTicketRow'

const { Text } = Typography

interface Props {
  person: TeamPerson
  /** The server's TEAM_TZ day (`TeamStatus.today`), so day labels need no browser time zone. */
  today: string
  isMe: boolean
  /** The page passes a Take button for the current user's own card only (U12). */
  renderTake?: (ticket: TeamTicket) => ReactNode
  /**
   * The person's personal WIP limit when a lead set one (D-01c), with the team per-person limit
   * for the tooltip. The page maps `GET /team/settings` overrides by user id; absent → no marker.
   */
  personalLimit?: { limit: number; teamLimit: number }
  /**
   * Today's team-level daily (`TeamStatus.daily`): the team day, zone and due time the daily line
   * needs (D-13). Absent (a server before 5.4) → no daily line.
   */
  teamDaily?: Pick<TeamDaily, 'day' | 'tz' | 'due_at'>
}

const ELLIPSIS: CSSProperties = {
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

/** `Active today`, `Active yesterday`, `Last active Tue, Nov 3` or `No activity yet` (U13, U17). */
const activityLine = (
  lastActiveOn: string | null,
  today: string,
  t: ReturnType<typeof useLanguageContext>['t'],
  language: Language,
) => {
  if (!lastActiveOn) return t('team.noActivity')
  const relative = relativeDay(lastActiveOn, today)
  if (relative === 'today') return t('team.activeToday')
  if (relative === 'yesterday') return t('team.activeYesterday')
  return t('team.lastActive', { day: formatTeamDay(lastActiveOn, today, language) })
}

const GROUPS = [
  { field: 'current', label: 'team.inProgress' },
  { field: 'in_review', label: 'team.inReview' },
  { field: 'blocked', label: 'team.blocked' },
] as const

/**
 * One teammate on the Team page (D-14, UI-SPEC "Team (/team)"): who they are, the day they were
 * last active, and what they run, grouped In progress / In review / Blocked, each group only when
 * non-empty. No counts, no percentages, no ranking: the card says what, never how much.
 *
 * A Free person (nothing in progress or in review) gets a calm lime `Free` tag (being free is not a problem) and the
 * server's suggested next ticket. Take arrives through `renderTake`, which the page passes for
 * the current user's own card only: Take assigns the caller, so on someone else's card it would
 * assign me, not them (U12). Stuck is flagged on the ticket row, never on the person (D-15):
 * `StuckReasonTags` shows `Stuck · N days` only for the age reason and the `DailyBlockerTag`
 * when a recent daily named the ticket (5.4 D-14, U30, by `reasons`), on the suggestion too.
 * Open PRs (D-26, U10) come after Blocked, in the server's order, only when there are any: the
 * PRs hanging off this person's work, each with its tickets' keys and only the tags that need
 * action (`Changes requested`, `CI failing`). Never a count of them.
 * After You / Free, the name row carries `Over WIP · n/m` while the person is over their WIP limit
 * and `limit N` when a lead set them a personal limit (Phase 5.4 D-07, D-01c, U10). Neither stops
 * anything: Take stays as it is.
 * The header block ends with the daily line, `Daily · posted 10:42` or `Daily · not posted yet`
 * (5.4 D-13, U11): a flag and a time, never a count or a streak.
 */
export const PersonCard = ({
  person,
  today,
  isMe,
  renderTake,
  personalLimit,
  teamDaily,
}: Props) => {
  const { token } = theme.useToken()
  const { language, t } = useLanguageContext()
  const label: CSSProperties = { fontSize: token.fontSizeSM }
  const openPrs = person.open_prs ?? []

  return (
    <Card size="small" style={{ height: '100%' }}>
      <Flex vertical gap={16}>
        <Flex vertical gap={4}>
          <Flex align="center" justify="space-between" gap={8} wrap>
            <Flex align="center" gap={8} style={{ flex: '1 1 160px', minWidth: 0 }}>
              <UserAvatar name={person.name} color={person.avatar_color} />
              <Flex vertical style={{ minWidth: 0 }}>
                {/* The tags wrap under a long name, which ellipsizes (UI-SPEC §4). Over WIP shows only
                    while over, so nobody within the limit gets a count (D-07); `wip` is
                    optional-chained for a server before 5.4. */}
                <Flex align="center" gap={4} wrap style={{ minWidth: 0 }}>
                  <Text strong title={person.name} style={ELLIPSIS}>
                    {person.name}
                  </Text>
                  {isMe && <Tag style={{ marginInlineEnd: 0 }}>{t('team.you')}</Tag>}
                  {person.free && (
                    <Tag color="lime" variant="outlined" style={{ marginInlineEnd: 0 }}>
                      {t('team.free')}
                    </Tag>
                  )}
                  {person.wip?.over && <OverWipTag count={person.wip.count} limit={person.wip.limit} />}
                  {personalLimit && (
                    <LimitOverrideTag limit={personalLimit.limit} teamLimit={personalLimit.teamLimit} />
                  )}
                </Flex>
                <Text type="secondary" title={`@${person.username}`} style={ELLIPSIS}>
                  @{person.username}
                </Text>
              </Flex>
            </Flex>
            <Text type="secondary" style={label}>
              {activityLine(person.last_active_on, today, t, language)}
            </Text>
          </Flex>
          {teamDaily && person.daily && (
            <DailyStatusLine
              userId={person.id}
              daily={person.daily}
              tz={teamDaily.tz}
              day={teamDaily.day}
              dueAt={teamDaily.due_at}
            />
          )}
        </Flex>

        {GROUPS.map(({ field, label: groupKey }) => {
          const tickets = person[field]
          if (tickets.length === 0) return null
          return (
            <Flex key={field} vertical gap={8}>
              <Text type="secondary" style={label}>
                {t(groupKey)}
              </Text>
              <Flex vertical>
                {tickets.map((ticket, i) => (
                  <TeamTicketRow
                    key={ticket.id}
                    ticket={ticket}
                    first={i === 0}
                    trailing={<StuckReasonTags ticket={ticket} today={today} />}
                  />
                ))}
              </Flex>
            </Flex>
          )
        })}

        {openPrs.length > 0 && (
          <Flex vertical gap={8}>
            <Text type="secondary" style={label}>
              {t('team.openPrs')}
            </Text>
            <Flex vertical>
              {openPrs.map((pr, i) => (
                <PrRow
                  key={`${pr.repo}#${pr.number}`}
                  pr={pr}
                  first={i === 0}
                  leading={<PrStateTag state={pr.state} compact />}
                  keySlot={<TicketKeyLinks keys={pr.ticket_keys} />}
                  trailing={
                    <>
                      {pr.review_state === 'changes_requested' && (
                        <ReviewTag state="changes_requested" compact />
                      )}
                      {pr.ci_state === 'failure' && <CiTag state="failure" compact />}
                    </>
                  }
                />
              ))}
            </Flex>
          </Flex>
        )}

        {person.free &&
          (person.suggested_next ? (
            <Flex vertical gap={8}>
              <Text type="secondary" style={label}>
                {t('team.suggestedNext')}
              </Text>
              <TeamTicketRow
                ticket={person.suggested_next}
                first
                trailing={
                  <>
                    <StuckReasonTags ticket={person.suggested_next} today={today} />
                    {renderTake?.(person.suggested_next)}
                  </>
                }
              />
            </Flex>
          ) : (
            <Text type="secondary">{t('team.nothingUnassigned')}</Text>
          ))}
      </Flex>
    </Card>
  )
}
