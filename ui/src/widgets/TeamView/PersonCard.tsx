import type { CSSProperties, ReactNode } from 'react'
import { Card, Flex, Tag, Typography, theme } from 'antd'
import { CiTag, PrRow, PrStateTag, ReviewTag } from '@/entities/GitHub'
import { StuckTag, type TeamPerson, type TeamTicket } from '@/entities/Team'
import { TicketKeyLinks } from '@/entities/Ticket'
import { formatTeamDay } from '@/shared/lib/formatTeamDay'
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
}

const ELLIPSIS: CSSProperties = {
  minWidth: 0,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}

/** `Active today`, `Active yesterday`, `Last active Tue, Nov 3` or `No activity yet` (U13, U17). */
const activityLine = (lastActiveOn: string | null, today: string) => {
  if (!lastActiveOn) return 'No activity yet'
  const day = formatTeamDay(lastActiveOn, today)
  return day === 'today' || day === 'yesterday' ? `Active ${day}` : `Last active ${day}`
}

const GROUPS = [
  { field: 'current', label: 'In progress' },
  { field: 'in_review', label: 'In review' },
  { field: 'blocked', label: 'Blocked' },
] as const

/**
 * One teammate on the Team page (D-14, UI-SPEC "Team (/team)"): who they are, the day they were
 * last active, and what they run, grouped In progress / In review / Blocked, each group only when
 * non-empty. No counts, no percentages, no ranking: the card says what, never how much.
 *
 * A Free person (nothing in progress or in review) gets a calm lime `Free` tag (being free is not a problem) and the
 * server's suggested next ticket. Take arrives through `renderTake`, which the page passes for
 * the current user's own card only: Take assigns the caller, so on someone else's card it would
 * assign me, not them (U12). Stuck is flagged on the ticket row, never on the person (D-15).
 * Open PRs (D-26, U10) come after Blocked, in the server's order, only when there are any: the
 * PRs hanging off this person's work, each with its tickets' keys and only the tags that need
 * action (`Changes requested`, `CI failing`). Never a count of them.
 */
export const PersonCard = ({ person, today, isMe, renderTake }: Props) => {
  const { token } = theme.useToken()
  const label: CSSProperties = { fontSize: token.fontSizeSM }
  const openPrs = person.open_prs ?? []

  return (
    <Card size="small" style={{ height: '100%' }}>
      <Flex vertical gap={16}>
        <Flex align="center" justify="space-between" gap={8} wrap>
          <Flex align="center" gap={8} style={{ flex: '1 1 160px', minWidth: 0 }}>
            <UserAvatar name={person.name} color={person.avatar_color} />
            <Flex vertical style={{ minWidth: 0 }}>
              <Flex align="center" gap={4} style={{ minWidth: 0 }}>
                <Text strong title={person.name} style={ELLIPSIS}>
                  {person.name}
                </Text>
                {isMe && <Tag style={{ marginInlineEnd: 0 }}>You</Tag>}
                {person.free && (
                  <Tag color="lime" variant="outlined" style={{ marginInlineEnd: 0 }}>
                    Free
                  </Tag>
                )}
              </Flex>
              <Text type="secondary" title={`@${person.username}`} style={ELLIPSIS}>
                @{person.username}
              </Text>
            </Flex>
          </Flex>
          <Text type="secondary" style={label}>
            {activityLine(person.last_active_on, today)}
          </Text>
        </Flex>

        {GROUPS.map(({ field, label: groupLabel }) => {
          const tickets = person[field]
          if (tickets.length === 0) return null
          return (
            <Flex key={field} vertical gap={8}>
              <Text type="secondary" style={label}>
                {groupLabel}
              </Text>
              <Flex vertical>
                {tickets.map((t, i) => (
                  <TeamTicketRow
                    key={t.id}
                    ticket={t}
                    first={i === 0}
                    trailing={t.stuck_days != null ? <StuckTag days={t.stuck_days} /> : undefined}
                  />
                ))}
              </Flex>
            </Flex>
          )
        })}

        {openPrs.length > 0 && (
          <Flex vertical gap={8}>
            <Text type="secondary" style={label}>
              Open PRs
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
                Suggested next:
              </Text>
              <TeamTicketRow
                ticket={person.suggested_next}
                first
                trailing={renderTake?.(person.suggested_next)}
              />
            </Flex>
          ) : (
            <Text type="secondary">Nothing unassigned in this cycle right now.</Text>
          ))}
      </Flex>
    </Card>
  )
}
