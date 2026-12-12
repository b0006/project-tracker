import { App, Button, Tooltip } from 'antd'
import { BranchesOutlined } from '@ant-design/icons'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  branchName?: string | null
}

// UI-SPEC "Copy branch" (D-06, D-07, U17): one click copies `git checkout -b <branch_name>`.
// The branch name is the server's value, copied unchanged. The UI never builds or edits the slug,
// so every surface agrees with what the GitHub integration parses later. The sidebar's Branch
// row is the manual fallback when the clipboard is refused.
export const CopyBranchButton = ({ branchName }: Props) => {
  const { message } = App.useApp()
  const { t } = useLanguageContext()
  if (!branchName) return null
  const command = `git checkout -b ${branchName}`

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command)
      message.success(t('ticketAction.branchCopied'))
    } catch {
      message.error(t('ticketAction.copyFailed'))
    }
  }

  return (
    <Tooltip title={command}>
      <Button icon={<BranchesOutlined />} onClick={copy}>
        {t('ticketAction.copyBranch')}
      </Button>
    </Tooltip>
  )
}
