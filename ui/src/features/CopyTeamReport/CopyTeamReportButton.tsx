import { App, Button, Tooltip } from 'antd'
import { CopyOutlined } from '@ant-design/icons'

interface Props {
  /** `team_text` exactly as the server sent it. */
  text: string
  /** Nothing to copy yet (nobody submitted). */
  disabled?: boolean
  /** Primary unless **Post to team chat** is the card's primary (UI-SPEC T11: one accent per card). */
  type?: 'primary' | 'default'
  /** Full width, for the stacked phone layout. */
  block?: boolean
}

// UI-SPEC "Copy team report" (D-12, U22): one click copies the server's team text byte for byte.
// The UI never re-assembles it, so what the lead pastes is what Phase 6 will post. The ChannelText
// block on the page stays selectable as the manual fallback when the clipboard is refused.
export const CopyTeamReportButton = ({
  text,
  disabled = false,
  type = 'primary',
  block = false,
}: Props) => {
  const { message } = App.useApp()

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      message.success('Team report copied. Paste it into «Еженедельные отчёты».')
    } catch {
      message.error("Couldn't copy. Select the text below and copy it by hand.")
    }
  }

  // A disabled button gets no pointer events, so the tooltip hangs on a wrapper.
  return (
    <Tooltip title={disabled ? 'Nothing to copy yet.' : undefined}>
      <span style={{ display: block ? 'block' : 'inline-block' }}>
        <Button
          type={type}
          block={block}
          icon={<CopyOutlined />}
          disabled={disabled}
          onClick={() => void copy()}
        >
          Copy team report
        </Button>
      </span>
    </Tooltip>
  )
}
