import type { TzItemRow } from '@/entities/TzItem'

/** One pickable ТЗ item; `text` is kept beside the label so the filter needs no label parsing. */
export interface TzOption {
  value: string
  label: string
  title: string
  text: string
}

/** A section's group of options (UI-SPEC U17: label `{code} · {title}`). */
export interface TzOptionGroup {
  label: string
  title: string
  options: TzOption[]
}

/**
 * The picker's options (D-14, UI-SPEC U17/U20): one group per section in the order the server
 * sent the items (spec order), each option `{code} · {text}` with the full text as its title.
 * Codes the ticket already links are left out, and a section with nothing left has no group.
 */
export const buildTzOptions = (
  items: readonly TzItemRow[],
  linked: ReadonlySet<string>,
): TzOptionGroup[] => {
  const groups = new Map<string, TzOptionGroup>()
  for (const item of items) {
    if (linked.has(item.code)) continue
    let group = groups.get(item.section)
    if (!group) {
      const label = `${item.section} · ${item.section_title}`
      group = { label, title: label, options: [] }
      groups.set(item.section, group)
    }
    group.options.push({
      value: item.code,
      label: `${item.code} · ${item.text}`,
      title: item.text,
      text: item.text,
    })
  }
  return [...groups.values()]
}

/**
 * The picker's search (UI-SPEC "Cyrillic search"): the code or the text contains the input,
 * `toLocaleLowerCase()` on both sides, so `канал` and `КАНАЛ` find the same items. A group never
 * matches by itself (rc-select then keeps every option in it): only its options are tested.
 */
export const matchTzOption = (input: string, option?: unknown): boolean => {
  if (typeof option !== 'object' || option === null) return false
  const { value, text } = option as Partial<TzOption>
  if (typeof value !== 'string') return false
  const q = input.trim().toLocaleLowerCase()
  if (!q) return true
  return (
    value.toLocaleLowerCase().includes(q) ||
    (typeof text === 'string' && text.toLocaleLowerCase().includes(q))
  )
}
