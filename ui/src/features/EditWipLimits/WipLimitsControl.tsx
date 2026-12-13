import { useRef, useState, type ReactNode } from 'react'
import {
  Alert,
  App,
  Button,
  Card,
  Collapse,
  Flex,
  Grid,
  InputNumber,
  Select,
  Skeleton,
  Typography,
  theme,
} from 'antd'
import { MinusCircleOutlined, PlusOutlined, UndoOutlined } from '@ant-design/icons'
import { useSelector } from 'react-redux'
import { selectIsLead } from '@/entities/User'
import {
  OVERRIDE_RANGE,
  WIP_LIMIT_FIELDS,
  WIP_LIMIT_RANGES,
  WipHistoryPopover,
  useGetTeamSettingsQuery,
  usePatchTeamSettingsMutation,
  wipLimitsSentence,
  type TeamSettings,
  type TeamSettingsPatch,
  type WipLimitField,
} from '@/entities/Wip'
import { errorMessage, getErrorCode, getErrorExtra } from '@/shared/api'
import { useLanguageContext } from '@/shared/lib/language'
import { UserAvatar } from '@/shared/ui/UserAvatar'
import { VisuallyHidden } from '@/shared/ui/VisuallyHidden'

const { Text } = Typography

/** One team field as the lead stages it: a value, or a reset to the env default. */
interface FieldState {
  value: number | null
  reset: boolean
}

type FormState = Record<WipLimitField, FieldState>

/** One staged personal limit; `value` is null while its field is empty. */
interface StagedOverride {
  user_id: number
  name: string
  value: number | null
}

type Person = { id: number; name: string; avatar_color?: string | null }

const initForm = (s: TeamSettings): FormState => ({
  person_limit: { value: s.wip.person_limit, reset: false },
  blocked_extra: { value: s.wip.blocked_extra, reset: false },
  review_limit: { value: s.wip.review_limit, reset: false },
})

const initOverrides = (s: TeamSettings): StagedOverride[] =>
  s.overrides.map((o) => ({ user_id: o.user_id, name: o.name, value: o.person_limit }))

type WipPatch = NonNullable<TeamSettingsPatch['wip']>
type OverridePatch = NonNullable<TeamSettingsPatch['overrides']>

/** The team fields that differ from the loaded answer, as the PATCH sends them (null = reset). */
const changedWip = (base: TeamSettings, form: FormState): WipPatch => {
  const out: WipPatch = {}
  for (const f of WIP_LIMIT_FIELDS) {
    if (form[f].reset) {
      if (base.overridden[f]) out[f] = null
    } else if (form[f].value !== base.wip[f]) {
      out[f] = form[f].value
    }
  }
  return out
}

/** Only the changed overrides: new or changed rows, then removed ones as `person_limit: null`. */
const changedOverrides = (base: TeamSettings, staged: StagedOverride[]): OverridePatch => {
  const loaded = new Map(base.overrides.map((o) => [o.user_id, o.person_limit]))
  const out: OverridePatch = []
  for (const o of staged) {
    if (loaded.get(o.user_id) !== o.value) out.push({ user_id: o.user_id, person_limit: o.value })
  }
  const kept = new Set(staged.map((o) => o.user_id))
  for (const o of base.overrides) {
    if (!kept.has(o.user_id)) out.push({ user_id: o.user_id, person_limit: null })
  }
  return out
}

/** A copy of `errors` without `key` (an error clears once its field or row changes). */
const without = <K extends string | number>(errors: Partial<Record<K, string>>, key: K) => {
  const next = { ...errors }
  delete next[key]
  return next
}

const prefill = (s: TeamSettings) => Math.min(s.wip.person_limit + 1, OVERRIDE_RANGE.max)

const inOverrideRange = (v: number | null): v is number =>
  v !== null && Number.isInteger(v) && v >= OVERRIDE_RANGE.min && v <= OVERRIDE_RANGE.max

interface Props {
  /** The Team status roster (active, non-system people) in roster order. */
  people: Person[]
}

/**
 * The WIP limits control on the Team page (D-01d, UI-SPEC §5): a lead edits the three team limits
 * and the personal overrides, staged until **Save limits**, which sends the revision they were
 * loaded at; a member reads them as one line. The server re-checks everything (`require_lead`,
 * the ranges, the revision); the copy here comes from `getErrorCode.ts` and the client's own
 * ranges, never from the server's detail.
 */
export const WipLimitsControl = ({ people }: Props) => {
  const { t, language } = useLanguageContext()
  const isLead = useSelector(selectIsLead)
  const { data, isError, refetch } = useGetTeamSettingsQuery()

  if (isError && !data) {
    return (
      <Alert
        type="error"
        showIcon
        title={t('wip.loadError')}
        description={t('settings.checkConnection')}
        action={<Button onClick={() => void refetch()}>{t('wip.reloadLimits')}</Button>}
      />
    )
  }
  if (!data) {
    const skeleton = <Skeleton active title={false} paragraph={{ rows: 1 }} />
    return isLead ? (
      <Card size="small" title={t('wip.title')}>
        {skeleton}
      </Card>
    ) : (
      skeleton
    )
  }
  if (!isLead) {
    return (
      <Flex wrap gap={8} align="center">
        <Text type="secondary">{wipLimitsSentence(data.wip, language)}</Text>
        <WipHistoryPopover history={data.history} />
      </Flex>
    )
  }
  return <LeadCard settings={data} people={people} reload={refetch} />
}

interface LeadCardProps {
  settings: TeamSettings
  people: Person[]
  /** RTK Query's `refetch`: on a failed read its answer still carries the last good `data`. */
  reload: () => PromiseLike<{ data?: TeamSettings; isSuccess: boolean; error?: unknown }>
}

const LeadCard = ({ settings, people, reload }: LeadCardProps) => {
  const { message } = App.useApp()
  const { t, language } = useLanguageContext()
  const { token } = theme.useToken()
  const screens = Grid.useBreakpoint()
  const phone = !screens.md
  const LABEL: Record<WipLimitField, string> = {
    person_limit: t('wip.perPerson'),
    blocked_extra: t('wip.extraWhenBlocked'),
    review_limit: t('wip.reviewQueue'),
  }
  const [patch, { isLoading: saving }] = usePatchTeamSettingsMutation()

  // The answer the form was initialised from: its revision goes with the next Save.
  const [base, setBase] = useState<TeamSettings>(settings)
  const [form, setForm] = useState<FormState>(() => initForm(settings))
  const [staged, setStaged] = useState<StagedOverride[]>(() => initOverrides(settings))
  const [addUser, setAddUser] = useState<number | undefined>(undefined)
  const [addValue, setAddValue] = useState<number | null>(() => prefill(settings))
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<WipLimitField, string>>>({})
  const [rowErrors, setRowErrors] = useState<Partial<Record<number, string>>>({})
  const [stale, setStale] = useState(false)
  const [panelOpen, setPanelOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [focused, setFocused] = useState<WipLimitField | null>(null)
  const busy = useRef(false)

  // Every adopted answer is the latest the form knows, so the stale alert goes with it (also when
  // Discard changes lets an already refetched newer answer in).
  const adopt = (s: TeamSettings) => {
    setStale(false)
    setBase(s)
    setForm(initForm(s))
    setStaged(initOverrides(s))
    setAddUser(undefined)
    setAddValue(prefill(s))
    setFieldErrors({})
    setRowErrors({})
  }

  const wip = changedWip(base, form)
  const wipChanged = Object.keys(wip).length > 0
  // A pending Add-override selection (a teammate picked or a number typed, not yet added) is
  // staged too: a refetch must not wipe it, and Discard changes or the row's Clear link clears it.
  // A row with no teammate and an empty number is cleared, whatever the prefill was.
  const pendingAdd = addUser !== undefined || (addValue !== null && addValue !== prefill(base))
  // A complete Add row (a teammate and a number in range) is saved with the rest, as if Add
  // override had been clicked; an incomplete one blocks Save until it is added or cleared, so
  // nothing the form shows as staged is silently dropped.
  const addPerson = people.find((p) => p.id === addUser)
  const pendingRow: StagedOverride | null =
    addPerson && inOverrideRange(addValue) && !staged.some((o) => o.user_id === addPerson.id)
      ? { user_id: addPerson.id, name: addPerson.name, value: addValue }
      : null
  const addBlocks = pendingAdd && pendingRow === null
  const toSave = pendingRow ? [...staged, pendingRow] : staged
  const overrides = changedOverrides(base, toSave)
  const dirty = wipChanged || overrides.length > 0 || pendingAdd
  // What Save would send; never while an incomplete Add row is pending.
  const sendable = !addBlocks && (wipChanged || overrides.length > 0)

  // Only a newer revision replaces the form, and only while nothing is staged: a same-revision
  // refetch (any ticket write invalidates 'team') carries the same values, a refetch never drops
  // typed values, and an older cached answer never replaces a saved one.
  if (!dirty && settings.revision > base.revision) adopt(settings)

  const setField = (f: WipLimitField, value: number | null) => {
    setForm((prev) => ({ ...prev, [f]: { value, reset: false } }))
    setFieldErrors((prev) => without(prev, f))
  }

  const resetField = (f: WipLimitField) => {
    setForm((prev) => ({ ...prev, [f]: { value: base.defaults[f], reset: true } }))
    setFieldErrors((prev) => without(prev, f))
  }

  const setOverride = (userId: number, value: number | null) => {
    setStaged((prev) => prev.map((o) => (o.user_id === userId ? { ...o, value } : o)))
    setRowErrors((prev) => without(prev, userId))
  }

  const removeOverride = (userId: number) => {
    setStaged((prev) => prev.filter((o) => o.user_id !== userId))
    setRowErrors((prev) => without(prev, userId))
  }

  const clearAdd = () => {
    setAddUser(undefined)
    setAddValue(prefill(base))
  }

  const addOverride = () => {
    const person = people.find((p) => p.id === addUser)
    if (!person || addValue === null) return
    setStaged((prev) => [...prev, { user_id: person.id, name: person.name, value: addValue }])
    clearAdd()
  }

  const discard = () => {
    setForm(initForm(base))
    setStaged(initOverrides(base))
    setAddUser(undefined)
    setAddValue(prefill(base))
    setFieldErrors({})
    setRowErrors({})
  }

  // Only a successful read replaces the form: a failed one still carries the cached `data` (the
  // answer the server just refused), so the staged values and the stale alert stay.
  const reloadLimits = async () => {
    const r = await reload()
    if (r.isSuccess && r.data) {
      adopt(r.data)
    } else {
      message.error(errorMessage(getErrorCode(r.error), language))
    }
  }

  /** Client checks: an empty field shows its range line and nothing is sent. */
  const checkEmpty = (staged: StagedOverride[]): boolean => {
    const fe: Partial<Record<WipLimitField, string>> = {}
    for (const f of WIP_LIMIT_FIELDS) {
      if (!form[f].reset && form[f].value === null)
        fe[f] = t('wip.emptyLine', { min: WIP_LIMIT_RANGES[f].min, max: WIP_LIMIT_RANGES[f].max })
    }
    const re: Record<number, string> = {}
    for (const o of staged)
      if (o.value === null) re[o.user_id] = t('wip.emptyLine', { min: OVERRIDE_RANGE.min, max: OVERRIDE_RANGE.max })
    setFieldErrors(fe)
    setRowErrors(re)
    if (Object.keys(re).length > 0) setPanelOpen(true)
    return Object.keys(fe).length === 0 && Object.keys(re).length === 0
  }

  /** Server codes land on their field or row (UI-SPEC §5 Errors); the rest are toasts. */
  const showServerError = (error: unknown, staged: StagedOverride[]) => {
    const code = getErrorCode(error)
    const extra = getErrorExtra(error)
    const userId = typeof extra.user_id === 'number' ? extra.user_id : undefined
    const rowShown = userId !== undefined && staged.some((o) => o.user_id === userId)
    switch (code) {
      case 'stale_settings':
        setStale(true)
        return
      case 'invalid_wip_limit': {
        // `field` is untrusted: an own key only, so `toString` never reads the prototype.
        const field = typeof extra.field === 'string' ? extra.field : undefined
        if (field !== undefined && Object.hasOwn(WIP_LIMIT_RANGES, field)) {
          const f = field as WipLimitField
          setFieldErrors({
            [f]: t('wip.outOfRangeLine', { min: WIP_LIMIT_RANGES[f].min, max: WIP_LIMIT_RANGES[f].max }),
          })
          return
        }
        if (field === 'override' && rowShown) {
          setRowErrors({ [userId]: t('wip.outOfRangeLine', { min: OVERRIDE_RANGE.min, max: OVERRIDE_RANGE.max }) })
          setPanelOpen(true)
          return
        }
        break
      }
      case 'invalid_wip_override':
        if (rowShown) {
          setRowErrors({ [userId]: errorMessage(code, language) })
          setPanelOpen(true)
          return
        }
        break
    }
    message.error(errorMessage(code, language))
  }

  const save = async () => {
    if (busy.current || saving || !sendable) return
    if (!checkEmpty(toSave)) return
    busy.current = true
    // The complete Add row joins the staged list now, so a refusal lands on its row.
    if (pendingRow) {
      setStaged(toSave)
      clearAdd()
    }
    const body: TeamSettingsPatch = { revision: base.revision }
    if (wipChanged) body.wip = wip
    if (overrides.length > 0) body.overrides = overrides
    try {
      const res = await patch({ teamSettingsPatch: body }).unwrap()
      adopt(res)
      setExpanded(false)
      message.success(t('wip.saved'))
    } catch (e) {
      showServerError(e, toSave)
    } finally {
      busy.current = false
    }
  }

  // The card's read-only parts show the newer of the cache and the adopted answer: right after a
  // save the cache still holds the old revision until its refetch lands (or if it fails).
  const shown = settings.revision >= base.revision ? settings : base
  const sentence = <Text type="secondary">{wipLimitsSentence(shown.wip, language)}</Text>

  // Below md the card starts as the members' line plus Edit limits (UI-SPEC U41).
  if (phone && !expanded) {
    return (
      <Flex wrap gap={8} align="center">
        {sentence}
        <WipHistoryPopover history={shown.history} />
        <Button onClick={() => setExpanded(true)}>{t('wip.editLimits')}</Button>
      </Flex>
    )
  }

  const small = { fontSize: token.fontSizeSM }
  const linkSize = phone ? 'middle' : 'small'

  const helper = (f: WipLimitField): ReactNode => {
    if (form[f].reset) return t('wip.resetSavesOnSave')
    if (base.overridden[f]) {
      return (
        <>
          {t('wip.defaultWithValue', { value: base.defaults[f] })}
          <Button
            type="link"
            size={linkSize}
            icon={<UndoOutlined aria-hidden />}
            onClick={() => resetField(f)}
            disabled={saving}
            style={{ padding: 0, height: 'auto' }}
          >
            {t('wip.resetToDefault')}
          </Button>
        </>
      )
    }
    return form[f].value === base.defaults[f] ? t('wip.default') : t('wip.defaultWithValue', { value: base.defaults[f] })
  }

  const fields = WIP_LIMIT_FIELDS.map((f) => {
    const id = `wip-limit-${f}`
    const error = fieldErrors[f]
    const range = t('wip.rangeLine', { min: WIP_LIMIT_RANGES[f].min, max: WIP_LIMIT_RANGES[f].max })
    return (
      <Flex key={f} vertical gap={4} style={phone ? { width: '100%' } : undefined}>
        <label htmlFor={id} style={small}>
          {LABEL[f]}
        </label>
        <InputNumber
          id={id}
          precision={0}
          min={WIP_LIMIT_RANGES[f].min}
          max={WIP_LIMIT_RANGES[f].max}
          prefix={f === 'blocked_extra' ? '+' : undefined}
          value={form[f].value}
          onChange={(v) => setField(f, typeof v === 'number' ? v : null)}
          onFocus={() => setFocused(f)}
          onBlur={() => setFocused((cur) => (cur === f ? null : cur))}
          readOnly={saving}
          status={error ? 'error' : undefined}
          aria-invalid={error ? true : undefined}
          aria-describedby={`${id}-range${error ? ` ${id}-error` : ''}`}
          // A staged reset shows the env default greyed until the Save.
          styles={form[f].reset ? { input: { color: token.colorTextTertiary } } : undefined}
          style={{ width: phone ? '100%' : 80 }}
        />
        <Text type="secondary" style={small} data-testid={`wip-helper-${f}`}>
          {helper(f)}
        </Text>
        <span id={`${id}-range`}>
          {focused === f ? (
            <Text type="secondary" style={small}>
              {range}
            </Text>
          ) : (
            <VisuallyHidden>{range}</VisuallyHidden>
          )}
        </span>
        {error && (
          <Text type="danger" style={small} role="alert" id={`${id}-error`}>
            {error}
          </Text>
        )}
      </Flex>
    )
  })

  const saveRow = (
    <Flex
      gap={8}
      align="center"
      wrap
      vertical={phone}
      style={phone ? { width: '100%' } : { alignSelf: 'center' }}
    >
      {dirty && (
        <Text type="secondary" style={small}>
          {t('wip.unsavedChanges')}
          <Button
            type="link"
            size={linkSize}
            onClick={discard}
            disabled={saving}
            style={{ padding: 0, height: 'auto' }}
          >
            {t('wip.discardChanges')}
          </Button>
        </Text>
      )}
      <Button
        type="primary"
        disabled={!sendable}
        loading={saving}
        block={phone}
        onClick={() => void save()}
        aria-describedby={addBlocks ? 'wip-add-pending' : undefined}
      >
        {t('wip.saveLimits')}
      </Button>
      {/* Visible text, not only the disabled button's description (a disabled button is not
          in the Tab order). */}
      {addBlocks && (
        <Text type="secondary" style={small} id="wip-add-pending">
          {t('wip.addOrClearFirst')}
        </Text>
      )}
    </Flex>
  )

  const stagedIds = new Set(staged.map((o) => o.user_id))
  const options = people
    .filter((p) => !stagedIds.has(p.id))
    .map((p) => ({ value: p.id, label: p.name }))
  const colorOf = (id: number) => people.find((p) => p.id === id)?.avatar_color ?? null
  const summary =
    staged.length === 0
      ? t('wip.none')
      : staged.map((o) => `${o.name} ${o.value ?? '–'}`).join(', ')
  const controlWidth = (w: number) => ({ width: phone ? '100%' : w })

  const overridesBody = (
    <Flex vertical gap={8}>
      <Text type="secondary" style={small}>
        {t('wip.overridesIntro')}
      </Text>
      {staged.length === 0 ? (
        <Text type="secondary">{t('wip.noOverrides')}</Text>
      ) : (
        staged.map((o) => {
          const error = rowErrors[o.user_id]
          const id = `wip-override-${o.user_id}`
          return (
            <Flex key={o.user_id} vertical gap={4} data-override-row="">
              <Flex gap={8} align="center" wrap>
                <UserAvatar name={o.name} size="small" color={colorOf(o.user_id)} />
                <Text style={{ overflowWrap: 'anywhere', minWidth: 0 }}>{o.name}</Text>
                <InputNumber
                  id={id}
                  aria-label={t('wip.personLimit', { name: o.name })}
                  precision={0}
                  min={OVERRIDE_RANGE.min}
                  max={OVERRIDE_RANGE.max}
                  value={o.value}
                  onChange={(v) => setOverride(o.user_id, typeof v === 'number' ? v : null)}
                  readOnly={saving}
                  status={error ? 'error' : undefined}
                  aria-invalid={error ? true : undefined}
                  aria-describedby={error ? `${id}-error` : undefined}
                  style={{ width: 80 }}
                />
                <Button
                  icon={<MinusCircleOutlined aria-hidden />}
                  aria-label={t('wip.removePersonLimit', { name: o.name })}
                  onClick={() => removeOverride(o.user_id)}
                  disabled={saving}
                >
                  {t('wip.removeLimit')}
                </Button>
              </Flex>
              {error && (
                <Text type="danger" style={small} role="alert" id={`${id}-error`}>
                  {error}
                </Text>
              )}
            </Flex>
          )
        })
      )}
      <Flex gap={8} align="center" wrap>
        <Select
          aria-label={t('wip.teammate')}
          placeholder={t('wip.pickTeammate')}
          showSearch
          optionFilterProp="label"
          options={options}
          value={addUser}
          allowClear
          // Clearing the teammate clears the whole Add row (its number goes back to the prefill).
          onChange={(v: number | undefined) => (v === undefined ? clearAdd() : setAddUser(v))}
          disabled={saving}
          style={controlWidth(200)}
        />
        <InputNumber
          aria-label={t('wip.newPersonalLimit')}
          precision={0}
          min={OVERRIDE_RANGE.min}
          max={OVERRIDE_RANGE.max}
          value={addValue}
          onChange={(v) => setAddValue(typeof v === 'number' ? v : null)}
          readOnly={saving}
          style={controlWidth(80)}
        />
        <Button
          icon={<PlusOutlined aria-hidden />}
          onClick={addOverride}
          disabled={saving || addUser === undefined || addValue === null}
        >
          {t('wip.addOverride')}
        </Button>
        {pendingAdd && (
          <Button type="link" size={linkSize} onClick={clearAdd} disabled={saving}>
            {t('wip.clear')}
          </Button>
        )}
      </Flex>
    </Flex>
  )

  return (
    <Card
      size="small"
      title={t('wip.title')}
      extra={<WipHistoryPopover history={shown.history} />}
    >
      <Flex vertical gap={16}>
        {stale && (
          <Alert
            type="warning"
            showIcon
            title={t('wip.stale')}
            action={<Button onClick={() => void reloadLimits()}>{t('wip.reloadLimits')}</Button>}
          />
        )}
        <Text type="secondary" style={small}>
          {t('wip.softLimits')}
        </Text>
        <Flex wrap gap={16} align="flex-start" vertical={phone}>
          {fields}
          {saveRow}
        </Flex>
        <Collapse
          ghost
          // An incomplete Add row blocks Save, so its panel does not collapse while it does: the
          // hint next to Save limits always points at a row on screen (R3 IN-03).
          activeKey={panelOpen ? ['overrides'] : []}
          onChange={(keys) => setPanelOpen(keys.includes('overrides') || addBlocks)}
          items={[
            {
              key: 'overrides',
              label: (
                <Flex gap={8} wrap>
                  <span>{t('wip.perPersonLimits')}</span>
                  <Text type="secondary" style={{ overflowWrap: 'anywhere' }}>
                    {summary}
                  </Text>
                </Flex>
              ),
              children: overridesBody,
            },
          ]}
        />
      </Flex>
    </Card>
  )
}
