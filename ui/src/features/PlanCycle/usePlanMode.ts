import { useSelector } from 'react-redux'
import { useSearchParams } from 'react-router-dom'
import { formatTicketKey, parseTicketRef } from '@/entities/Ticket'
import { selectIsLead } from '@/entities/User'

// A valid ref becomes its key (`ul-42`, `42`, `#42` → `UL-42`) so picks compare by key. A ref
// that is no ticket key is set aside: sending it would make the server reject the whole plan.
const readKeys = (value: string | null) => {
  const keys: string[] = []
  const invalid: string[] = []
  for (const raw of (value ?? '').split(',')) {
    const trimmed = raw.trim()
    if (!trimmed) continue
    const id = parseTicketRef(trimmed)
    if (id === null) {
      if (!invalid.includes(trimmed)) invalid.push(trimmed)
      continue
    }
    const key = formatTicketKey(id)
    if (!keys.includes(key)) keys.push(key)
  }
  return { keys, invalid }
}

const parseKeys = (keys: string[]) => readKeys(keys.join(',')).keys

/**
 * The picks a URL holds, made safe to send (WR-UI-03). Refs that are no ticket key are left out,
 * and so is a key found in both lists: the server refuses a plan that adds and removes the same
 * ticket, and a pasted link doesn't say which one was meant. Both are reported, so the page can
 * say what it left out.
 */
const resolve = (params: URLSearchParams) => {
  const add = readKeys(params.get('add'))
  const remove = readKeys(params.get('remove'))
  const conflicts = add.keys.filter((k) => remove.keys.includes(k))
  const invalid = [...add.invalid, ...remove.invalid.filter((r) => !add.invalid.includes(r))]
  return {
    add: add.keys.filter((k) => !conflicts.includes(k)),
    remove: remove.keys.filter((k) => !conflicts.includes(k)),
    ignored: { invalid, conflicts },
  }
}

export interface PlanIgnored {
  /** Refs from the URL that are no ticket key, as typed. */
  invalid: string[]
  /** Keys that were in both `add` and `remove`. */
  conflicts: string[]
}

const NOTHING_IGNORED: PlanIgnored = { invalid: [], conflicts: [] }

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
  const picks = active ? resolve(params) : null
  const add = picks?.add ?? []
  const remove = picks?.remove ?? []
  const ignored = picks?.ignored ?? NOTHING_IGNORED

  const update = (change: (next: URLSearchParams) => void) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        change(next)
        return next
      },
      { replace: true },
    )

  // Every edit writes both lists from what the page shows, so whatever was left out of the URL
  // goes, and the latest action wins: picking a key to add takes it off the remove list, and the
  // other way round.
  const edit = (next: (cur: { add: string[]; remove: string[] }) => { add: string[]; remove: string[] }) =>
    update((p) => {
      const cur = resolve(p)
      const out = next({ add: cur.add, remove: cur.remove })
      const nextAdd = parseKeys(out.add)
      const nextRemove = parseKeys(out.remove)
      const added = nextAdd.filter((k) => !cur.add.includes(k))
      const removed = nextRemove.filter((k) => !cur.remove.includes(k))
      write(p, 'add', nextAdd.filter((k) => !removed.includes(k)))
      write(p, 'remove', nextRemove.filter((k) => !added.includes(k)))
    })

  const enter = (preset: PlanPreset = {}) =>
    update((p) => {
      p.set('plan', '1')
      const presetAdd = parseKeys(preset.add ?? [])
      write(p, 'add', presetAdd)
      write(p, 'remove', parseKeys(preset.remove ?? []).filter((k) => !presetAdd.includes(k)))
    })

  const setAdd = (keys: string[]) => edit((cur) => ({ ...cur, add: keys }))
  const setRemove = (keys: string[]) => edit((cur) => ({ ...cur, remove: keys }))
  const toggleAdd = (key: string) => edit((cur) => ({ ...cur, add: toggle(cur.add, key) }))
  const toggleRemove = (key: string) => edit((cur) => ({ ...cur, remove: toggle(cur.remove, key) }))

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

  return {
    active,
    add,
    remove,
    ignored,
    enter,
    toggleAdd,
    toggleRemove,
    setAdd,
    setRemove,
    exit,
    clear,
  }
}

export type PlanMode = ReturnType<typeof usePlanMode>
