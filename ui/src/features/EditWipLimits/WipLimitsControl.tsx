import { useRef, useState } from 'react'
import { App, Button, Card, Flex, InputNumber, Typography, theme } from 'antd'
import { useSelector } from 'react-redux'
import { selectIsLead } from '@/entities/User'
import {
  WIP_LIMIT_FIELDS,
  WIP_LIMIT_RANGES,
  useGetTeamSettingsQuery,
  usePatchTeamSettingsMutation,
  wipLimitsSentence,
  type TeamSettings,
  type TeamSettingsPatch,
  type WipLimitField,
} from '@/entities/Wip'
import { errorMessage, getErrorCode } from '@/shared/api'

const { Text } = Typography

const LABEL: Record<WipLimitField, string> = {
  person_limit: 'Per person',
  blocked_extra: 'Extra when blocked',
  review_limit: 'Review queue',
}

/** One team field as the lead stages it. */
interface FieldState {
  value: number | null
}

type FormState = Record<WipLimitField, FieldState>

const initForm = (s: TeamSettings): FormState => ({
  person_limit: { value: s.wip.person_limit },
  blocked_extra: { value: s.wip.blocked_extra },
  review_limit: { value: s.wip.review_limit },
})

/** The team fields that differ from the loaded answer, as the PATCH sends them. */
const changedWip = (base: TeamSettings, form: FormState): NonNullable<TeamSettingsPatch['wip']> => {
  const out: NonNullable<TeamSettingsPatch['wip']> = {}
  for (const f of WIP_LIMIT_FIELDS) {
    if (form[f].value !== base.wip[f]) out[f] = form[f].value
  }
  return out
}

interface Props {
  /** The Team status roster (active, non-system people) in roster order. */
  people: { id: number; name: string; avatar_color?: string | null }[]
}

/**
 * The WIP limits control on the Team page (D-01d, UI-SPEC §5): a lead edits the three team limits
 * and saves them with the revision they were loaded at; a member reads them as one line. The
 * server re-checks everything (`require_lead`, ranges, the revision).
 */
export const WipLimitsControl = ({ people }: Props) => {
  const isLead = useSelector(selectIsLead)
  const { data } = useGetTeamSettingsQuery()

  if (!data) return null
  if (!isLead) return <Text type="secondary">{wipLimitsSentence(data.wip)}</Text>
  return <LeadCard settings={data} people={people} />
}

const LeadCard = ({ settings }: { settings: TeamSettings; people: Props['people'] }) => {
  const { message } = App.useApp()
  const { token } = theme.useToken()
  const [patch, { isLoading: saving }] = usePatchTeamSettingsMutation()
  // The answer the form was initialised from: its revision goes with the next Save.
  const [base, setBase] = useState<TeamSettings>(settings)
  const [form, setForm] = useState<FormState>(() => initForm(settings))
  const busy = useRef(false)

  const adopt = (s: TeamSettings) => {
    setBase(s)
    setForm(initForm(s))
  }

  const wip = changedWip(base, form)
  const dirty = Object.keys(wip).length > 0

  // A newer answer (a refetch after another write) replaces the form only while nothing is staged,
  // so a refetch never drops typed values. An older cached answer never replaces a saved one.
  if (settings !== base && !dirty && settings.revision >= base.revision) adopt(settings)

  const setValue = (f: WipLimitField, value: number | null) =>
    setForm((prev) => ({ ...prev, [f]: { value } }))

  const save = async () => {
    if (busy.current || !dirty) return
    busy.current = true
    try {
      const res = await patch({ teamSettingsPatch: { revision: base.revision, wip } }).unwrap()
      adopt(res)
      message.success('WIP limits saved.')
    } catch (e) {
      message.error(errorMessage(getErrorCode(e)))
    } finally {
      busy.current = false
    }
  }

  return (
    <Card size="small" title="WIP limits">
      <Flex vertical gap={16}>
        <Text type="secondary" style={{ fontSize: token.fontSizeSM }}>
          Soft limits: people get a warning, nothing is blocked.
        </Text>
        <Flex wrap gap={16} align="flex-end">
          {WIP_LIMIT_FIELDS.map((f) => {
            const id = `wip-limit-${f}`
            return (
              <Flex key={f} vertical gap={4}>
                <label htmlFor={id} style={{ fontSize: token.fontSizeSM }}>
                  {LABEL[f]}
                </label>
                <InputNumber
                  id={id}
                  precision={0}
                  min={WIP_LIMIT_RANGES[f].min}
                  max={WIP_LIMIT_RANGES[f].max}
                  prefix={f === 'blocked_extra' ? '+' : undefined}
                  value={form[f].value}
                  onChange={(v) => setValue(f, typeof v === 'number' ? v : null)}
                  readOnly={saving}
                  style={{ width: 80 }}
                />
              </Flex>
            )
          })}
          <Button type="primary" disabled={!dirty} loading={saving} onClick={() => void save()}>
            Save limits
          </Button>
        </Flex>
      </Flex>
    </Card>
  )
}
