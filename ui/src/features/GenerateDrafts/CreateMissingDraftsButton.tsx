import { useRef, useState } from 'react'
import { App, Button, Tooltip } from 'antd'
import { FileAddOutlined } from '@ant-design/icons'
import { useCreateMissingDraftsMutation } from '@/entities/Report'
import { errorMessage, getErrorCode } from '@/shared/api'
import { counted } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  /** `current`, `previous` or the week's key, as the page asked for the team report. */
  cycle: string
  /** Every missing member already has a draft. */
  disabled?: boolean
}

// English keeps `plural`'s wording exactly; the Russian forms follow the numeral.
const PEOPLE = {
  one: 'person',
  many: 'people',
  ruOne: 'человека',
  ruFew: 'человек',
  ruMany: 'человек',
}

/**
 * Create a draft for every roster member who has none this week or last week (D-05, UI-SPEC U21).
 * It never overwrites a draft, so there is no confirm. The ref guard stops a double click before
 * the loading state has rendered; the team report refetches through the `reports` tag.
 */
export const CreateMissingDraftsButton = ({ cycle, disabled = false }: Props) => {
  const { message } = App.useApp()
  const { language, t } = useLanguageContext()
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
          ? t('report.allHadDrafts')
          : t('report.draftsCreated', { people: counted(created, language, PEOPLE) }),
      )
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    } finally {
      inFlight.current = false
      setLoading(false)
    }
  }

  // A disabled button gets no pointer events, so the tooltip hangs on a wrapper.
  return (
    <Tooltip title={disabled ? t('report.everyoneHasDraft') : undefined}>
      <span style={{ display: 'inline-block' }}>
        <Button
          icon={<FileAddOutlined />}
          loading={loading}
          disabled={disabled}
          onClick={() => void create()}
        >
          {t('report.createDrafts')}
        </Button>
      </span>
    </Tooltip>
  )
}
