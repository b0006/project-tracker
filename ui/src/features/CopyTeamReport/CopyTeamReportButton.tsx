import { App, Button } from 'antd'
import { CopyOutlined } from '@ant-design/icons'

interface Props {
  /** `team_text` exactly as the server sent it. */
  text: string
  disabled?: boolean
}

// UI-SPEC "Copy team report" (D-12, U22): one click copies the server's team text byte for byte.
// The UI never re-assembles it, so what the lead pastes is what Phase 6 will post. The ChannelText
// block on the page stays selectable as the manual fallback when the clipboard is refused.
export const CopyTeamReportButton = ({ text, disabled = false }: Props) => {
  const { message } = App.useApp()

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      message.success('Team report copied. Paste it into «Еженедельные отчёты».')
    } catch {
      message.error("Couldn't copy. Select the text below and copy it by hand.")
    }
  }

  return (
    <Button type="primary" icon={<CopyOutlined />} disabled={disabled} onClick={copy}>
      Copy team report
    </Button>
  )
}
