import { useRef, useState } from 'react'
import { App, Button } from 'antd'
import { StopOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useCloseCycleMutation, type CloseCycleResult, type Cycle } from '@/entities/Cycle'
import { errorMessage, getErrorCode } from '@/shared/api'
import { getRouteCycles } from '@/shared/const/router'
import type { Language } from '@/shared/const/languages'
import { counted, type TranslationKey } from '@/shared/lib/i18n'
import { useLanguageContext } from '@/shared/lib/language'

interface Props {
  cycle: Pick<Cycle, 'key'>
}

type Translator = (key: TranslationKey, params?: Record<string, string | number>) => string

const TICKET_FORMS = { one: 'ticket', ruOne: 'тикет', ruFew: 'тикета', ruMany: 'тикетов' }
const UNFINISHED_FORMS = {
  one: 'unfinished ticket',
  ruOne: 'незавершённый тикет',
  ruFew: 'незавершённых тикета',
  ruMany: 'незавершённых тикетов',
}
const FINISHED_FORMS = {
  one: 'finished ticket',
  ruOne: 'готовый тикет',
  ruFew: 'готовых тикета',
  ruMany: 'готовых тикетов',
}

const confirmContent = (r: CloseCycleResult, language: Language, t: Translator): string => {
  const successor = r.successor_key ?? t('cycles.close.nextWeek')
  const carry =
    r.to_carry > 0
      ? t('cycles.close.carry', {
          n: counted(r.to_carry, language, UNFINISHED_FORMS),
          successor,
        })
      : t('cycles.close.noCarry')
  const finished = t(r.finished === 1 ? 'cycles.close.finishedOne' : 'cycles.close.finishedMany', {
    n: counted(r.finished, language, FINISHED_FORMS),
  })
  return `${t('cycles.close.notOver')} ${carry} ${finished} ${t('cycles.close.reopen')}`
}

// A race with another close returns the stored summary (`already_closed`): it reads as the same
// success, with the count the first close carried.
const carriedOf = (r: CloseCycleResult) => {
  if (!r.already_closed) return r.to_carry
  const carried = r.summary?.carried
  return typeof carried === 'number' ? carried : 0
}

/**
 * Close the active week early (D-14, UI-SPEC "Close cycle", U12): a preview (`confirm: false`)
 * gives the counts, a danger confirm says what will happen, and only its OK sends
 * `confirm: true`. The lazy close runs on every read, so the active week always ends in the
 * future: a manual close is always early, and the copy says so. Lead-only; the page decides
 * visibility and the server's `forbidden` stays the boundary.
 */
export const CloseCycleButton = ({ cycle }: Props) => {
  const { message, modal } = App.useApp()
  const navigate = useNavigate()
  const { language, t } = useLanguageContext()
  const [closeCycle] = useCloseCycleMutation()
  const inFlight = useRef(false)
  const [previewing, setPreviewing] = useState(false)

  const successText = (key: string, r: CloseCycleResult): string => {
    const n = carriedOf(r)
    return n > 0 && r.successor_key
      ? t('cycles.close.closedCarried', {
          key,
          n: counted(n, language, TICKET_FORMS),
          successor: r.successor_key,
        })
      : t('cycles.close.closed', { key })
  }

  const confirmClose = async () => {
    try {
      const result = await closeCycle({
        cycle: cycle.key,
        closeCycleRequest: { confirm: true },
      }).unwrap()
      message.success(successText(cycle.key, result))
      navigate(getRouteCycles(), { replace: true })
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
    }
  }

  const start = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setPreviewing(true)
    let preview: CloseCycleResult
    try {
      preview = await closeCycle({
        cycle: cycle.key,
        closeCycleRequest: { confirm: false },
      }).unwrap()
    } catch (e: unknown) {
      message.error(errorMessage(getErrorCode(e), language))
      return
    } finally {
      inFlight.current = false
      setPreviewing(false)
    }
    modal.confirm({
      title: t('cycles.close.title', { key: cycle.key }),
      content: confirmContent(preview, language, t),
      okText: t('cycles.close.button'),
      okButtonProps: { danger: true },
      cancelText: t('cycles.close.cancel'),
      // Returning the promise keeps the OK button loading until the close lands.
      onOk: confirmClose,
    })
  }

  return (
    <Button danger icon={<StopOutlined />} loading={previewing} onClick={() => void start()}>
      {t('cycles.close.button')}
    </Button>
  )
}
