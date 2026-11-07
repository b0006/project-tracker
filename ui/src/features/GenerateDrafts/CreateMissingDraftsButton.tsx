import { useRef, useState } from 'react'
import { App, Button, Tooltip } from 'antd'
import { FileAddOutlined } from '@ant-design/icons'
import { useCreateMissingDraftsMutation } from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { plural } from '@/shared/lib/plural'

interface Props {
  /** `current`, `previous` or the week's key, as the page asked for the team report. */
  cycle: string
  /** Every missing member already has a draft. */
  disabled?: boolean
}

/**
 * Create a draft for every roster member who has none this week or last week (D-05, UI-SPEC U21).
 * It never overwrites a draft, so there is no confirm. The ref guard stops a double click before
 * the loading state has rendered; the team report refetches through the `reports` tag.
 */
export const CreateMissingDraftsButton = ({ cycle, disabled = false }: Props) => {
  const { message } = App.useApp()
  const [createMissingDrafts] = useCreateMissingDraftsMutation()
  const inFlight = useRef(false)
  const [loading, setLoading] = useState(false)

  const create = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setLoading(true)
    try {
      const { created } = await createMissingDrafts({ createDraftsRequest: { cycle } }).unwrap()
      message.success(
        created === 0
          ? 'Everyone already had a draft.'
          : `Created drafts for ${plural(created, 'person', 'people')}.`,
      )
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }

  // A disabled button gets no pointer events, so the tooltip hangs on a wrapper.
  return (
    <Tooltip title={disabled ? 'Everyone missing already has a draft.' : undefined}>
      <span style={{ display: 'inline-block' }}>
        <Button
          icon={<FileAddOutlined />}
          loading={loading}
          disabled={disabled}
          onClick={() => void create()}
        >
          Create missing drafts
        </Button>
      </span>
    </Tooltip>
  )
}
