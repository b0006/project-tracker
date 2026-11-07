import { useSelector } from 'react-redux'
import { useSearchParams } from 'react-router-dom'
import { formatTicketKey, parseTicketRef } from '@/entities/Ticket'
import { selectIsLead } from '@/entities/User'

// A valid ref becomes its key (`ul-42`, `42`, `#42` → `UL-42`) so picks compare by key. An invalid
// one is kept as typed: the server rejects it in the preview with `invalid_ticket_key`.
const parseKeys = (value: string | null): string[] => {
  const out: string[] = []
  for (const raw of (value ?? '').split(',')) {
    const trimmed = raw.trim()
    if (!trimmed) continue
    const id = parseTicketRef(trimmed)
    const key = id === null ? trimmed : formatTicketKey(id)
    if (!out.includes(key)) out.push(key)
  }
  return out
}

const write = (params: URLSearchParams, name: string, keys: string[]) => {
  if (keys.length) params.set(name, keys.join(','))
  else params.delete(name)
}

const toggle = (keys: string[], key: string) =>
  keys.includes(key) ? keys.filter((k) => k !== key) : [...keys, key]

export interface PlanPreset {
  add?: string[]
  remove?: string[]
}

/**
 * Plan mode state (D-18/D-19, UI-SPEC U7): `?plan=1&add=UL-3,UL-7&remove=UL-5`, so a refresh or a
 * pasted link keeps the picks. Only a lead is ever in Plan mode: for a member `?plan=1` is
 * ignored, and when a lead is demoted mid-plan `selectIsLead` turns false and the mode goes away.
 * The URL is a convenience, never the guard: the server's `forbidden` is.
 */
export const usePlanMode = () => {
  const isLead = useSelector(selectIsLead)
  const [params, setParams] = useSearchParams()
  const active = isLead && params.get('plan') === '1'
  const add = active ? parseKeys(params.get('add')) : []
  const remove = active ? parseKeys(params.get('remove')) : []

  const update = (change: (next: URLSearchParams) => void) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        change(next)
        return next
      },
      { replace: true },
    )

  const enter = (preset: PlanPreset = {}) =>
    update((p) => {
      p.set('plan', '1')
      write(p, 'add', parseKeys((preset.add ?? []).join(',')))
      write(p, 'remove', parseKeys((preset.remove ?? []).join(',')))
    })

  const setAdd = (keys: string[]) => update((p) => write(p, 'add', parseKeys(keys.join(','))))
  const setRemove = (keys: string[]) =>
    update((p) => write(p, 'remove', parseKeys(keys.join(','))))
  const toggleAdd = (key: string) =>
    update((p) => write(p, 'add', toggle(parseKeys(p.get('add')), key)))
  const toggleRemove = (key: string) =>
    update((p) => write(p, 'remove', toggle(parseKeys(p.get('remove')), key)))

  const clear = () =>
    update((p) => {
      p.delete('add')
      p.delete('remove')
    })

  const exit = () =>
    update((p) => {
      p.delete('plan')
      p.delete('add')
      p.delete('remove')
    })

  return { active, add, remove, enter, toggleAdd, toggleRemove, setAdd, setRemove, exit, clear }
}

export type PlanMode = ReturnType<typeof usePlanMode>
