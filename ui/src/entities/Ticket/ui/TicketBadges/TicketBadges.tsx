import { Space, Tag, Tooltip } from 'antd'
import { PlusCircleOutlined, RetweetOutlined } from '@ant-design/icons'

interface Props {
  /** The ticket's badge fields; both the hand-written `Ticket` and the generated response fit. */
  ticket: {
    added_mid_cycle?: boolean | null
    carry_count?: number | null
    cycle_key?: string | null
  }
}

/**
 * The Mid-cycle and Carried ×N badges (CYC-04, CYC-06; UI-SPEC "Badges", D-16, D-27). Outlined
 * cyan / magenta presets that no status, priority or type uses, each with an icon, text and an
 * aria-label, so colour is never the only cue. Renders nothing when neither applies, so a board
 * card without badges keeps its height.
 */
export const TicketBadges = ({ ticket }: Props) => {
  const mid = ticket.added_mid_cycle === true
  const carried = ticket.carry_count ?? 0
  if (!mid && carried < 1) return null

  return (
    <Space size={4} wrap>
      {mid && (
        <Tooltip title={`Added to ${ticket.cycle_key ?? 'this cycle'} after the cycle started.`}>
          <Tag
            color="cyan"
            variant="outlined"
            icon={<PlusCircleOutlined />}
            aria-label="Added mid-cycle"
            style={{ marginInlineEnd: 0 }}
          >
            Mid-cycle
          </Tag>
        </Tooltip>
      )}
      {carried >= 1 && (
        <Tooltip
          title={
            carried === 1
              ? 'Carried over from the previous cycle.'
              : `Carried over from ${carried} earlier cycles.`
          }
        >
          <Tag
            color="magenta"
            variant="outlined"
            icon={<RetweetOutlined />}
            aria-label={`Carried over ${carried} ${carried === 1 ? 'time' : 'times'}`}
            style={{ marginInlineEnd: 0 }}
          >
            {`Carried ×${carried}`}
          </Tag>
        </Tooltip>
      )}
    </Space>
  )
}
